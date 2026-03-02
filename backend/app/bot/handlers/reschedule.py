"""Handler for /cambiar -- appointment rescheduling flow via ConversationHandler."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import joinedload
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from backend.app.bot.handlers.cancel import (
    _DAY_NAMES,
    _MONTH_NAMES,
    _format_appointment_button,
    get_upcoming_appointments,
)
from backend.app.bot.handlers.start import get_or_create_client
from backend.app.bot.handlers.booking import get_dates_with_availability
from backend.app.bot.keyboards import date_keyboard, time_keyboard
from backend.app.core.config import settings
from backend.app.core.database import async_session_factory
from backend.app.models.appointment import Appointment
from backend.app.services.appointment_service import reschedule_appointment
from backend.app.services.availability import get_available_slots

logger = logging.getLogger(__name__)

# Conversation states
SELECT_RESCHEDULE_APPT, SELECT_NEW_DATE, SELECT_NEW_TIME, CONFIRM_RESCHEDULE = range(4)


# ---------------------------------------------------------------------------
# Telegram handlers
# ---------------------------------------------------------------------------


async def cambiar_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Entry point for /cambiar -- show upcoming appointments to reschedule."""
    telegram_id = update.effective_user.id
    business_id = uuid.UUID(settings.BUSINESS_ID)

    async with async_session_factory() as db:
        client, is_new = await get_or_create_client(db, telegram_id, business_id)
        await db.commit()

    if is_new or client is None:
        await update.message.reply_text(
            "Primero necesitas registrarte. Usa /start para comenzar."
        )
        return ConversationHandler.END

    async with async_session_factory() as db:
        appointments = await get_upcoming_appointments(db, telegram_id, business_id)

    if not appointments:
        await update.message.reply_text("No tienes citas pendientes para cambiar.")
        return ConversationHandler.END

    buttons = [
        [InlineKeyboardButton(text=_format_appointment_button(appt), callback_data=str(appt.id))]
        for appt in appointments
    ]
    await update.message.reply_text(
        "🔄 ¿Qué cita quieres cambiar de hora?",
        reply_markup=InlineKeyboardMarkup(buttons),
    )
    return SELECT_RESCHEDULE_APPT


async def select_reschedule_appt_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle appointment selection -> show available dates."""
    query = update.callback_query
    await query.answer()

    appointment_id = query.data
    context.user_data["reschedule_appointment_id"] = appointment_id
    business_id = uuid.UUID(settings.BUSINESS_ID)

    async with async_session_factory() as db:
        result = await db.execute(
            select(Appointment)
            .options(joinedload(Appointment.service))
            .where(Appointment.id == uuid.UUID(appointment_id))
        )
        appt = result.scalar_one_or_none()

    if appt is None:
        await query.edit_message_text("Esa cita ya no existe.")
        return ConversationHandler.END

    context.user_data["reschedule_service_id"] = str(appt.service_id)
    context.user_data["reschedule_service_name"] = appt.service.name if appt.service else "Servicio"
    context.user_data["reschedule_service_duration"] = appt.service.duration_minutes if appt.service else 30

    day_name = _DAY_NAMES[appt.start_at.weekday()]
    month_name = _MONTH_NAMES[appt.start_at.month]
    time_str = appt.start_at.strftime("%H:%M")
    service_name = appt.service.name if appt.service else "Servicio"

    async with async_session_factory() as db:
        dates = await get_dates_with_availability(db, business_id, appt.service_id)

    if not dates:
        await query.edit_message_text(
            "No hay disponibilidad en los próximos días. Inténtalo más tarde."
        )
        return ConversationHandler.END

    await query.edit_message_text(
        f"📅 Cambiando: *{service_name}* del {day_name} {appt.start_at.day} {month_name} a las {time_str}\n\n"
        f"¿Qué nuevo día prefieres?",
        reply_markup=date_keyboard(dates),
        parse_mode="Markdown",
    )
    return SELECT_NEW_DATE


async def select_new_date_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle new date selection -> show available time slots."""
    query = update.callback_query
    await query.answer()

    from datetime import date
    new_date = date.fromisoformat(query.data)
    context.user_data["reschedule_date"] = query.data
    business_id = uuid.UUID(settings.BUSINESS_ID)
    service_id = uuid.UUID(context.user_data["reschedule_service_id"])
    appt_id = uuid.UUID(context.user_data["reschedule_appointment_id"])

    async with async_session_factory() as db:
        # Temporarily exclude this appointment from slot calculation
        slots = await get_available_slots(
            db, business_id, new_date, service_id, exclude_appointment_id=appt_id
        )

    if not slots:
        async with async_session_factory() as db:
            dates = await get_dates_with_availability(db, business_id, service_id)
        if not dates:
            await query.edit_message_text("No hay disponibilidad. Inténtalo más tarde.")
            return ConversationHandler.END
        await query.edit_message_text(
            "No hay horas disponibles ese día. ¿Qué otro día te viene bien?",
            reply_markup=date_keyboard(dates),
        )
        return SELECT_NEW_DATE

    await query.edit_message_text(
        f"🕐 ¿A qué hora?",
        reply_markup=time_keyboard(slots),
    )
    return SELECT_NEW_TIME


async def select_new_time_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle new time selection -> show confirmation."""
    query = update.callback_query
    await query.answer()

    slot_start = query.data  # "HH:MM"
    context.user_data["reschedule_new_time"] = slot_start
    service_name = context.user_data["reschedule_service_name"]
    duration = context.user_data["reschedule_service_duration"]
    new_date_str = context.user_data["reschedule_date"]

    from datetime import date
    new_date = date.fromisoformat(new_date_str)
    day_name = _DAY_NAMES[new_date.weekday()]
    month_name = _MONTH_NAMES[new_date.month]

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Sí, cambiar", callback_data="confirm_reschedule"),
            InlineKeyboardButton("❌ No, mantener", callback_data="keep"),
        ]
    ])
    await query.edit_message_text(
        f"✂️ *{service_name}* ({duration} min)\n"
        f"📅 {day_name} {new_date.day} {month_name} a las {slot_start}\n\n"
        f"¿Confirmas el cambio?",
        reply_markup=kb,
        parse_mode="Markdown",
    )
    return CONFIRM_RESCHEDULE


async def confirm_reschedule_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle final confirmation of reschedule."""
    query = update.callback_query
    await query.answer()

    if query.data == "keep":
        await query.edit_message_text("👍 Tu cita se mantiene sin cambios.")
        return ConversationHandler.END

    appointment_id = uuid.UUID(context.user_data["reschedule_appointment_id"])
    new_date_str = context.user_data["reschedule_date"]
    new_time_str = context.user_data["reschedule_new_time"]
    duration = context.user_data["reschedule_service_duration"]

    from datetime import date, time as dtime
    new_date = date.fromisoformat(new_date_str)
    h, m = map(int, new_time_str.split(":"))
    new_start = datetime(new_date.year, new_date.month, new_date.day, h, m, tzinfo=timezone.utc)
    new_end = new_start + timedelta(minutes=duration)

    try:
        async with async_session_factory() as db:
            await reschedule_appointment(db, appointment_id, new_start, business_id)
            await db.commit()
    except LookupError:
        await query.edit_message_text("Esa cita ya no existe.")
        return ConversationHandler.END
    except ValueError as exc:
        await query.edit_message_text(f"❌ {exc}")
        return ConversationHandler.END
    except Exception as exc:
        logger.exception("Reschedule failed: %s", exc)
        await query.edit_message_text("❌ No se pudo cambiar la cita. Inténtalo de nuevo.")
        return ConversationHandler.END

    day_name = _DAY_NAMES[new_date.weekday()]
    month_name = _MONTH_NAMES[new_date.month]
    await query.edit_message_text(
        f"✅ ¡Cita cambiada!\n"
        f"📅 {day_name} {new_date.day} {month_name} a las {new_time_str}"
    )
    return ConversationHandler.END


# Matches natural language reschedule intent without requiring a command
_RESCHEDULE_FILTER = (
    filters.TEXT
    & ~filters.COMMAND
    & filters.Regex(
        r"(?i)(cambia[r]?|cambio|modifica[r]?|modif[ií]car|mover|move[r]?|"
        r"otra hora|diferente hora|cambiar mi cita|quiero cambiar|cambiar la cita|"
        r"cambiar hora|cambio de hora|quiero mover|quiero modificar)"
    )
)


def build_reschedule_conversation() -> ConversationHandler:
    """Build the reschedule ConversationHandler.

    Entry points: /cambiar command OR any message matching reschedule keywords.
    The keyword filter fires before the natural_booking catch-all so the user
    never needs to type a slash command.
    """
    return ConversationHandler(
        entry_points=[
            CommandHandler("cambiar", cambiar_command),
            MessageHandler(_RESCHEDULE_FILTER, cambiar_command),
        ],
        states={
            SELECT_RESCHEDULE_APPT: [CallbackQueryHandler(select_reschedule_appt_callback)],
            SELECT_NEW_DATE: [CallbackQueryHandler(select_new_date_callback)],
            SELECT_NEW_TIME: [CallbackQueryHandler(select_new_time_callback)],
            CONFIRM_RESCHEDULE: [CallbackQueryHandler(confirm_reschedule_callback)],
        },
        fallbacks=[
            CommandHandler("cambiar", cambiar_command),
            MessageHandler(_RESCHEDULE_FILTER, cambiar_command),
        ],
    )

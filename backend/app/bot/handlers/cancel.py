"""Handler for /cancelar -- appointment cancellation flow via ConversationHandler."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
)

from backend.app.bot.handlers.start import get_or_create_client
from backend.app.core.config import settings
from backend.app.core.database import async_session_factory
from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.services.appointment_service import cancel_appointment

logger = logging.getLogger(__name__)

# Conversation states
SELECT_CANCEL_APPT, CONFIRM_CANCEL = range(2)

# Spanish day names (Monday=0 ... Sunday=6)
_DAY_NAMES = [
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
]

_MONTH_NAMES = [
    "",
    "Ene",
    "Feb",
    "Mar",
    "Abr",
    "May",
    "Jun",
    "Jul",
    "Ago",
    "Sep",
    "Oct",
    "Nov",
    "Dic",
]


# ---------------------------------------------------------------------------
# Business logic (testable without Telegram context)
# ---------------------------------------------------------------------------


async def get_upcoming_appointments(
    db: AsyncSession,
    telegram_id: int,
    business_id: uuid.UUID,
) -> list[Appointment]:
    """Get confirmed appointments in the future for this client."""
    now = datetime.now(timezone.utc)

    # Find client by telegram_id
    client_result = await db.execute(
        select(Client).where(
            Client.business_id == business_id,
            Client.telegram_id == telegram_id,
        )
    )
    client = client_result.scalar_one_or_none()
    if client is None:
        return []

    result = await db.execute(
        select(Appointment)
        .options(joinedload(Appointment.service))
        .where(
            Appointment.client_id == client.id,
            Appointment.business_id == business_id,
            Appointment.status == "confirmed",
            Appointment.start_at > now,
        )
        .order_by(Appointment.start_at.asc())
    )
    return list(result.scalars().all())


def _format_appointment_button(appt: Appointment) -> str:
    """Format an appointment as button text: '📅 Lunes 6 Ene 09:00 - Corte'."""
    day_name = _DAY_NAMES[appt.start_at.weekday()]
    month_name = _MONTH_NAMES[appt.start_at.month]
    time_str = appt.start_at.strftime("%H:%M")
    service_name = appt.service.name if appt.service else "Servicio"
    return f"\U0001f4c5 {day_name} {appt.start_at.day} {month_name} {time_str} - {service_name}"


# ---------------------------------------------------------------------------
# Telegram handlers
# ---------------------------------------------------------------------------


async def cancelar_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Entry point for /cancelar -- show list of upcoming appointments."""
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
        await update.message.reply_text("No tienes citas pendientes.")
        return ConversationHandler.END

    buttons = [
        [
            InlineKeyboardButton(
                text=_format_appointment_button(appt),
                callback_data=str(appt.id),
            )
        ]
        for appt in appointments
    ]
    kb = InlineKeyboardMarkup(buttons)
    await update.message.reply_text(
        "\U0001f5d3 \u00bfQu\u00e9 cita quieres cancelar?", reply_markup=kb
    )
    return SELECT_CANCEL_APPT


async def select_cancel_appt_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle appointment selection -> show confirmation."""
    query = update.callback_query
    await query.answer()

    appointment_id = query.data
    context.user_data["cancel_appointment_id"] = appointment_id
    business_id = uuid.UUID(settings.BUSINESS_ID)

    # Load appointment details for summary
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

    day_name = _DAY_NAMES[appt.start_at.weekday()]
    month_name = _MONTH_NAMES[appt.start_at.month]
    time_str = appt.start_at.strftime("%H:%M")
    service_name = appt.service.name if appt.service else "Servicio"
    duration = appt.service.duration_minutes if appt.service else 0

    summary = (
        f"\U0001f4c5 {day_name} {appt.start_at.day} {month_name} - {time_str}\n"
        f"\u2702\ufe0f {service_name} ({duration} min)\n\n"
        "\u00bfEst\u00e1s seguro/a?"
    )

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text="\u2705 S\u00ed, cancelar", callback_data="confirm_cancel"
                ),
                InlineKeyboardButton(
                    text="\u274c No, mantener", callback_data="keep"
                ),
            ]
        ]
    )
    await query.edit_message_text(summary, reply_markup=kb)
    return CONFIRM_CANCEL


async def confirm_cancel_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle confirm/keep decision for cancellation."""
    query = update.callback_query
    await query.answer()

    if query.data == "keep":
        await query.edit_message_text("\U0001f44d Tu cita se mantiene.")
        return ConversationHandler.END

    # Confirm cancel
    appointment_id = uuid.UUID(context.user_data["cancel_appointment_id"])
    business_id = uuid.UUID(settings.BUSINESS_ID)

    try:
        async with async_session_factory() as db:
            await cancel_appointment(db, appointment_id, business_id)
            await db.commit()
    except (LookupError, PermissionError) as exc:
        logger.warning("Cancel failed: %s", exc)
        await query.edit_message_text(
            "\u274c No se pudo cancelar la cita. Int\u00e9ntalo de nuevo."
        )
        return ConversationHandler.END

    await query.edit_message_text("\u2705 Tu cita ha sido cancelada.")
    return ConversationHandler.END


def build_cancel_conversation() -> ConversationHandler:
    """Build the /cancelar ConversationHandler."""
    return ConversationHandler(
        entry_points=[CommandHandler("cancelar", cancelar_command)],
        states={
            SELECT_CANCEL_APPT: [
                CallbackQueryHandler(select_cancel_appt_callback),
            ],
            CONFIRM_CANCEL: [
                CallbackQueryHandler(confirm_cancel_callback),
            ],
        },
        fallbacks=[CommandHandler("cancelar", cancelar_command)],
    )

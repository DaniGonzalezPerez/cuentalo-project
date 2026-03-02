"""Handler for /reservar -- booking flow via ConversationHandler."""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
)

from backend.app.bot.handlers.start import get_or_create_client
from backend.app.bot.keyboards import (
    confirm_keyboard,
    date_keyboard,
    service_keyboard,
    time_keyboard,
)
from backend.app.core.config import settings
from backend.app.core.database import async_session_factory
from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.service import Service
from backend.app.services.appointment_service import create_appointment
from backend.app.services.availability import get_available_slots

logger = logging.getLogger(__name__)

# Conversation states
SELECT_SERVICE, SELECT_DATE, SELECT_TIME, CONFIRM_BOOKING = range(4)

MAX_DAILY_BOOKINGS = 3


# ---------------------------------------------------------------------------
# Business logic (testable without Telegram context)
# ---------------------------------------------------------------------------


async def get_active_services(
    db: AsyncSession,
    business_id: uuid.UUID,
) -> list[Service]:
    """Return active services for a business."""
    result = await db.execute(
        select(Service).where(
            Service.business_id == business_id,
            Service.is_active.is_(True),
        )
    )
    return list(result.scalars().all())


async def get_dates_with_availability(
    db: AsyncSession,
    business_id: uuid.UUID,
    service_id: uuid.UUID,
    start_date: date | None = None,
    days: int = 7,
) -> list[tuple[date, int]]:
    """Return list of (date, slot_count) for the next N days, excluding zero-slot days."""
    if start_date is None:
        start_date = date.today()

    result: list[tuple[date, int]] = []
    for offset in range(days):
        d = start_date + timedelta(days=offset)
        slots = await get_available_slots(db, business_id, d, service_id)
        if slots:
            result.append((d, len(slots)))
    return result


async def check_daily_booking_limit(
    db: AsyncSession,
    client_id: uuid.UUID,
    business_id: uuid.UUID,
    target_date: date,
    max_bookings: int = MAX_DAILY_BOOKINGS,
) -> bool:
    """Return True if the client can still book on target_date."""
    day_start = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    result = await db.execute(
        select(func.count())
        .select_from(Appointment)
        .where(
            and_(
                Appointment.client_id == client_id,
                Appointment.business_id == business_id,
                Appointment.status == "confirmed",
                Appointment.start_at >= day_start,
                Appointment.start_at < day_end,
            )
        )
    )
    count = result.scalar_one()
    return count < max_bookings


# ---------------------------------------------------------------------------
# Telegram handlers
# ---------------------------------------------------------------------------


async def reservar_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Entry point for /reservar -- show service list."""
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

    context.user_data["client_id"] = str(client.id)

    async with async_session_factory() as db:
        services = await get_active_services(db, business_id)

    if not services:
        await update.message.reply_text(
            "No hay servicios disponibles en este momento."
        )
        return ConversationHandler.END

    service_dicts = [
        {
            "id": str(s.id),
            "name": s.name,
            "duration_minutes": s.duration_minutes,
            "price": float(s.price) if s.price else None,
        }
        for s in services
    ]
    kb = service_keyboard(service_dicts)
    await update.message.reply_text(
        "\U0001f487 \u00bfQu\u00e9 servicio necesitas?", reply_markup=kb
    )
    return SELECT_SERVICE


async def select_service_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle service selection -> show available dates."""
    query = update.callback_query
    await query.answer()

    service_id_str = query.data
    context.user_data["service_id"] = service_id_str
    business_id = uuid.UUID(settings.BUSINESS_ID)
    service_id = uuid.UUID(service_id_str)

    # Store service details for summary
    async with async_session_factory() as db:
        result = await db.execute(
            select(Service).where(Service.id == service_id)
        )
        service = result.scalar_one_or_none()
        if service:
            context.user_data["service_name"] = service.name
            context.user_data["service_price"] = float(service.price) if service.price else None
            context.user_data["service_duration"] = service.duration_minutes

    async with async_session_factory() as db:
        dates = await get_dates_with_availability(db, business_id, service_id)

    if not dates:
        await query.edit_message_text(
            "No hay disponibilidad en los pr\u00f3ximos 7 d\u00edas.\n"
            "Int\u00e9ntalo m\u00e1s tarde o usa /reservar para elegir otro servicio."
        )
        return ConversationHandler.END

    kb = date_keyboard(dates)
    await query.edit_message_text(
        "\U0001f4c5 \u00bfQu\u00e9 d\u00eda prefieres?", reply_markup=kb
    )
    return SELECT_DATE


async def select_date_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle date selection -> show available time slots."""
    query = update.callback_query
    await query.answer()

    date_str = query.data
    context.user_data["date"] = date_str
    business_id = uuid.UUID(settings.BUSINESS_ID)
    service_id = uuid.UUID(context.user_data["service_id"])
    target_date = date.fromisoformat(date_str)

    async with async_session_factory() as db:
        slots = await get_available_slots(db, business_id, target_date, service_id)

    if not slots:
        async with async_session_factory() as db:
            dates = await get_dates_with_availability(db, business_id, service_id)
        if not dates:
            await query.edit_message_text(
                "Ya no quedan huecos en los próximos 7 días. Inténtalo más tarde."
            )
            return ConversationHandler.END
        kb = date_keyboard(dates)
        await query.edit_message_text(
            "Ya no quedan huecos para ese día. ¿Qué otro día te viene bien?",
            reply_markup=kb,
        )
        return SELECT_DATE

    kb = time_keyboard(slots)
    await query.edit_message_text(
        "\U0001f550 \u00bfA qu\u00e9 hora?", reply_markup=kb
    )
    return SELECT_TIME


async def select_time_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle time selection -> show confirmation summary."""
    query = update.callback_query
    await query.answer()

    time_str = query.data
    context.user_data["time"] = time_str

    service_name = context.user_data.get("service_name", "")
    service_price = context.user_data.get("service_price")
    service_duration = context.user_data.get("service_duration")
    date_str = context.user_data["date"]

    price_line = f"\U0001f4b0 Precio: {service_price:.0f}\u20ac\n" if service_price else ""
    duration_line = f"\u23f1 Duraci\u00f3n: {service_duration} min\n" if service_duration else ""

    summary = (
        "\U0001f4cb Tu cita:\n"
        f"\U0001f4cc Servicio: {service_name}\n"
        f"{price_line}"
        f"{duration_line}"
        f"\U0001f4c5 Fecha: {date_str}\n"
        f"\U0001f550 Hora: {time_str}\n\n"
        "\u00bfConfirmar?"
    )
    kb = confirm_keyboard()
    await query.edit_message_text(summary, reply_markup=kb)
    return CONFIRM_BOOKING


async def confirm_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle confirm/cancel decision."""
    query = update.callback_query
    await query.answer()

    if query.data == "cancel":
        await query.edit_message_text(
            "\u274c Reserva cancelada. Puedes volver a intentar con /reservar"
        )
        return ConversationHandler.END

    # Confirm booking
    business_id = uuid.UUID(settings.BUSINESS_ID)
    client_id = uuid.UUID(context.user_data["client_id"])
    service_id = uuid.UUID(context.user_data["service_id"])
    date_str = context.user_data["date"]
    time_str = context.user_data["time"]

    target_date = date.fromisoformat(date_str)
    hour, minute = map(int, time_str.split(":"))
    start_at = datetime.combine(
        target_date, time(hour, minute), tzinfo=timezone.utc
    )

    # Anti-spam check
    async with async_session_factory() as db:
        can_book = await check_daily_booking_limit(
            db, client_id, business_id, target_date
        )

    if not can_book:
        await query.edit_message_text(
            "\u274c Has alcanzado el m\u00e1ximo de 3 reservas por d\u00eda."
        )
        return ConversationHandler.END

    try:
        async with async_session_factory() as db:
            await create_appointment(
                db,
                business_id=business_id,
                service_id=service_id,
                start_at=start_at,
                client_id=client_id,
                source="telegram",
            )
            await db.commit()
    except ValueError as exc:
        logger.warning("Booking failed: %s", exc)
        await query.edit_message_text(
            "\u274c Ese horario ya no est\u00e1 disponible.\n"
            "Usa /reservar para elegir otro."
        )
        return ConversationHandler.END

    await query.edit_message_text(
        "\u2705 \u00a1Cita confirmada! Te recordaremos antes de tu cita."
    )
    return ConversationHandler.END


def build_booking_conversation() -> ConversationHandler:
    """Build the /reservar ConversationHandler."""
    return ConversationHandler(
        entry_points=[CommandHandler("reservar", reservar_command)],
        states={
            SELECT_SERVICE: [
                CallbackQueryHandler(select_service_callback),
            ],
            SELECT_DATE: [
                CallbackQueryHandler(select_date_callback),
            ],
            SELECT_TIME: [
                CallbackQueryHandler(select_time_callback),
            ],
            CONFIRM_BOOKING: [
                CallbackQueryHandler(confirm_callback),
            ],
        },
        fallbacks=[CommandHandler("reservar", reservar_command)],
    )

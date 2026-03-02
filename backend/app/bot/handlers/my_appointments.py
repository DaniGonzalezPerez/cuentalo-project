"""Handler for /miscitas -- list upcoming appointments."""
from __future__ import annotations

import logging
import uuid

from telegram import Update
from telegram.ext import ContextTypes

from backend.app.bot.handlers.cancel import (
    _DAY_NAMES,
    _MONTH_NAMES,
    get_upcoming_appointments,
)
from backend.app.bot.handlers.start import get_or_create_client
from backend.app.core.config import settings
from backend.app.core.database import async_session_factory

logger = logging.getLogger(__name__)


async def miscitas_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle /miscitas -- show list of upcoming appointments."""
    telegram_id = update.effective_user.id
    business_id = uuid.UUID(settings.BUSINESS_ID)

    async with async_session_factory() as db:
        client, is_new = await get_or_create_client(db, telegram_id, business_id)
        await db.commit()

    if is_new or client is None:
        await update.message.reply_text(
            "Primero necesitas registrarte. Usa /start para comenzar."
        )
        return

    async with async_session_factory() as db:
        appointments = await get_upcoming_appointments(db, telegram_id, business_id)

    if not appointments:
        await update.message.reply_text(
            "No tienes citas programadas. Puedes reservar con /reservar"
        )
        return

    lines = ["\U0001f4cb Tus pr\u00f3ximas citas:\n"]
    for appt in appointments:
        day_name = _DAY_NAMES[appt.start_at.weekday()]
        month_name = _MONTH_NAMES[appt.start_at.month]
        time_str = appt.start_at.strftime("%H:%M")
        service_name = appt.service.name if appt.service else "Servicio"
        duration = appt.service.duration_minutes if appt.service else 0
        lines.append(
            f"\U0001f4c5 {day_name} {appt.start_at.day} {month_name} - {time_str}\n"
            f"\u2702\ufe0f {service_name} ({duration} min)"
        )

    await update.message.reply_text("\n\n".join(lines))

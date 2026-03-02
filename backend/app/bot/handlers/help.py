"""Handlers for /ayuda and /horarios commands."""
from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Update
from telegram.ext import ContextTypes

from backend.app.core.config import settings
from backend.app.core.database import async_session_factory
from backend.app.models.schedule import Schedule

logger = logging.getLogger(__name__)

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

HELP_TEXT = (
    "\u2139\ufe0f Comandos disponibles:\n\n"
    "/reservar - Reservar una cita\n"
    "/miscitas - Ver tus pr\u00f3ximas citas\n"
    "/cancelar - Cancelar una cita\n"
    "/horarios - Ver horario del negocio\n"
    "/ayuda - Ver esta ayuda"
)


# ---------------------------------------------------------------------------
# Business logic (testable without Telegram context)
# ---------------------------------------------------------------------------


async def get_formatted_schedule(
    db: AsyncSession,
    business_id: uuid.UUID,
) -> str:
    """Get business schedule formatted as a string."""
    result = await db.execute(
        select(Schedule)
        .where(Schedule.business_id == business_id)
        .order_by(Schedule.day_of_week, Schedule.start_time)
    )
    schedules = list(result.scalars().all())

    # Group by day_of_week
    day_blocks: dict[int, list[str]] = {}
    for s in schedules:
        block = f"{s.start_time.strftime('%H:%M')} - {s.end_time.strftime('%H:%M')}"
        day_blocks.setdefault(s.day_of_week, []).append(block)

    lines = []
    for dow in range(7):
        day_name = _DAY_NAMES[dow]
        if dow in day_blocks:
            blocks_str = ", ".join(day_blocks[dow])
            lines.append(f"{day_name}: {blocks_str}")
        else:
            lines.append(f"{day_name}: Cerrado")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Telegram handlers
# ---------------------------------------------------------------------------


async def ayuda_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle /ayuda -- show available commands."""
    await update.message.reply_text(HELP_TEXT)


async def horarios_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle /horarios -- show business schedule."""
    business_id = uuid.UUID(settings.BUSINESS_ID)

    async with async_session_factory() as db:
        schedule_text = await get_formatted_schedule(db, business_id)

    await update.message.reply_text(f"\U0001f550 Horario:\n\n{schedule_text}")

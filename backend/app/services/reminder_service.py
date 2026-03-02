"""Reminder scheduler -- sends Telegram reminders before appointments."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Bot

from backend.app.core.database import async_session_factory
from backend.app.models.appointment import Appointment
from backend.app.models.business import Business
from backend.app.models.client import Client

logger = logging.getLogger(__name__)

scheduler: AsyncIOScheduler | None = None


# ---------------------------------------------------------------------------
# Testable query helpers
# ---------------------------------------------------------------------------


async def get_pending_reminders(
    db: AsyncSession,
) -> list[tuple[Appointment, Business, Client]]:
    """Return appointments that need a reminder sent now.

    Criteria:
    - status = 'confirmed'
    - reminder_sent = False
    - start_at BETWEEN now AND (now + business.reminder_hours)
    - client has a telegram_id
    - business has a telegram_bot_token

    The reminder-window check (start_at <= now + reminder_hours) is
    evaluated in Python after fetching candidates, because interval
    arithmetic with a column value is not portable across databases.
    """
    now = datetime.now(timezone.utc)

    stmt = (
        select(Appointment, Business, Client)
        .join(Business, Appointment.business_id == Business.id)
        .join(Client, Appointment.client_id == Client.id)
        .where(
            and_(
                Appointment.status == "confirmed",
                Appointment.reminder_sent.is_(False),
                Appointment.start_at > now,
                Client.telegram_id.isnot(None),
                Business.telegram_bot_token.isnot(None),
            )
        )
    )

    result = await db.execute(stmt)
    rows = result.all()

    # Filter by per-business reminder window in Python.
    pending: list[tuple[Appointment, Business, Client]] = []
    for appointment, business, client in rows:
        cutoff = now + timedelta(hours=business.reminder_hours)
        # Ensure start_at is tz-aware for comparison (SQLite may return naive).
        start = appointment.start_at
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if start <= cutoff:
            pending.append((appointment, business, client))

    return pending


async def mark_reminder_sent(
    db: AsyncSession, appointment_id: uuid.UUID
) -> None:
    """Set reminder_sent = True for the given appointment."""
    result = await db.execute(
        select(Appointment).where(Appointment.id == appointment_id)
    )
    appointment = result.scalar_one()
    appointment.reminder_sent = True
    await db.flush()


# ---------------------------------------------------------------------------
# Telegram send helper
# ---------------------------------------------------------------------------


async def send_reminder(
    bot_token: str, telegram_id: int, appointment: Appointment
) -> bool:
    """Send a single reminder message. Returns True on success."""
    bot = Bot(token=bot_token)
    message = (
        f"\u23f0 Recordatorio de cita\n\n"
        f"\U0001f4c5 {appointment.start_at.strftime('%A %d de %B')}\n"
        f"\U0001f550 {appointment.start_at.strftime('%H:%M')}\n"
        f"\u2702\ufe0f Servicio\n\n"
        f"\u00a1Te esperamos!"
    )
    try:
        await bot.send_message(chat_id=telegram_id, text=message)
        return True
    except Exception as exc:
        logger.error("Failed to send reminder to %s: %s", telegram_id, exc)
        return False


# ---------------------------------------------------------------------------
# Scheduler job
# ---------------------------------------------------------------------------


async def check_and_send_reminders() -> None:
    """Called every 5 minutes by the scheduler.

    Queries pending reminders across all businesses and sends
    Telegram messages. Failed sends are logged and retried next cycle.
    """
    async with async_session_factory() as db:
        try:
            pending = await get_pending_reminders(db)
        except Exception:
            logger.exception("Failed to query pending reminders")
            return

        for appointment, business, client in pending:
            success = await send_reminder(
                business.telegram_bot_token,
                client.telegram_id,
                appointment,
            )
            if success:
                try:
                    await mark_reminder_sent(db, appointment.id)
                    await db.commit()
                except Exception:
                    logger.exception(
                        "Failed to mark reminder sent for %s",
                        appointment.id,
                    )
                    await db.rollback()
            # If send failed, do nothing -- will retry next cycle.


# ---------------------------------------------------------------------------
# Scheduler lifecycle
# ---------------------------------------------------------------------------


def start_scheduler() -> None:
    """Start the reminder scheduler (idempotent).

    Creates a fresh AsyncIOScheduler if one does not exist or the
    previous one was shut down.
    """
    global scheduler  # noqa: PLW0603
    if scheduler is None or not scheduler.running:
        scheduler = AsyncIOScheduler()
    scheduler.add_job(
        check_and_send_reminders,
        IntervalTrigger(minutes=5),
        id="reminder_checker",
        replace_existing=True,
    )
    if not scheduler.running:
        scheduler.start()


def stop_scheduler() -> None:
    """Stop the scheduler gracefully."""
    global scheduler  # noqa: PLW0603
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)

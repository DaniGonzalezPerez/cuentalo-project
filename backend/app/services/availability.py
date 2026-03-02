"""Availability algorithm -- compute open time slots for a given date and service."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.appointment import Appointment
from backend.app.models.closed_day import ClosedDay
from backend.app.models.schedule import Schedule
from backend.app.models.service import Service

SLOT_INCREMENT_MINUTES = 15


def _ensure_utc(dt: datetime) -> datetime:
    """Ensure a datetime is timezone-aware (UTC).

    SQLite returns naive datetimes; PostgreSQL returns aware ones.
    This normalises both to UTC.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


async def get_available_slots(
    db: AsyncSession,
    business_id: uuid.UUID,
    target_date: date,
    service_id: uuid.UUID,
    exclude_appointment_id: uuid.UUID | None = None,
) -> list[dict[str, str]]:
    """Return available time slots for *target_date* and *service_id*.

    Algorithm:
    1. Load schedule blocks for the date's day_of_week.
    2. Load service to get duration_minutes.
    3. Load confirmed appointments for that date.
    4. Generate candidate slots at 15-minute intervals within each block.
    5. Filter out slots that overlap with any confirmed appointment.

    Returns an empty list when the day is closed, the service is
    inactive / not found, or every slot is booked.
    """
    # 0. Check if this date is a closed day for the business
    result = await db.execute(
        select(ClosedDay).where(
            and_(
                ClosedDay.business_id == business_id,
                ClosedDay.date == target_date,
            )
        )
    )
    if result.scalar_one_or_none() is not None:
        return []

    # 1. Validate service
    result = await db.execute(
        select(Service).where(
            Service.id == service_id,
            Service.business_id == business_id,
            Service.is_active.is_(True),
        )
    )
    service = result.scalar_one_or_none()
    if service is None:
        return []

    duration = timedelta(minutes=service.duration_minutes)

    # 2. Load schedule blocks for this day of week
    day_of_week = target_date.weekday()  # 0=Monday
    result = await db.execute(
        select(Schedule)
        .where(
            Schedule.business_id == business_id,
            Schedule.day_of_week == day_of_week,
        )
        .order_by(Schedule.start_time)
    )
    blocks = result.scalars().all()
    if not blocks:
        return []

    # 3. Load confirmed appointments for this date
    day_start = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    appt_filter = and_(
        Appointment.business_id == business_id,
        Appointment.status == "confirmed",
        Appointment.start_at >= day_start,
        Appointment.start_at < day_end,
    )
    if exclude_appointment_id is not None:
        appt_filter = and_(appt_filter, Appointment.id != exclude_appointment_id)

    result = await db.execute(select(Appointment).where(appt_filter))
    appointments = result.scalars().all()

    # 4 + 5. Generate candidate slots, filtering out overlapping ones
    slots: list[dict[str, str]] = []
    increment = timedelta(minutes=SLOT_INCREMENT_MINUTES)

    for block in blocks:
        block_start = datetime.combine(target_date, block.start_time, tzinfo=timezone.utc)
        block_end = datetime.combine(target_date, block.end_time, tzinfo=timezone.utc)

        cursor = block_start
        while cursor + duration <= block_end:
            slot_start = cursor
            slot_end = cursor + duration

            # Check overlap: slot [start, end) vs appointment [start_at, end_at)
            overlaps = any(
                slot_start < _ensure_utc(appt.end_at)
                and slot_end > _ensure_utc(appt.start_at)
                for appt in appointments
            )
            if not overlaps:
                slots.append(
                    {
                        "start": slot_start.strftime("%H:%M"),
                        "end": slot_end.strftime("%H:%M"),
                    }
                )
            cursor += increment

    return slots

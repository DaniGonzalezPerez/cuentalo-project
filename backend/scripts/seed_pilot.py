"""Seed script for pilot hairdresser.

Creates a sample business with services and weekly schedule.
Idempotent: skips creation if the pilot business already exists.

Run with:
    python -m backend.scripts.seed_pilot
"""
from __future__ import annotations

import asyncio
import logging
from datetime import time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import async_session_factory
from backend.app.core.security import hash_password
from backend.app.models.business import Business
from backend.app.models.schedule import Schedule
from backend.app.models.service import Service

logger = logging.getLogger(__name__)

PILOT_EMAIL = "maria@cuadralo.com"
PILOT_PASSWORD = "pilot2024!"

SERVICES: list[tuple[str, int, Decimal]] = [
    ("Corte de pelo", 30, Decimal("15.00")),
    ("Corte y peinado", 45, Decimal("20.00")),
    ("Tinte", 90, Decimal("45.00")),
    ("Mechas", 120, Decimal("65.00")),
    ("Peinado especial", 60, Decimal("30.00")),
    ("Lavado y secado", 30, Decimal("12.00")),
    ("Barba", 20, Decimal("10.00")),
    ("Corte infantil", 20, Decimal("10.00")),
]

# day_of_week: 0=Monday ... 6=Sunday
WEEKDAY_SHIFTS: list[tuple[time, time]] = [
    (time(9, 0), time(13, 30)),
    (time(16, 0), time(20, 0)),
]
SATURDAY_SHIFTS: list[tuple[time, time]] = [
    (time(9, 0), time(14, 0)),
]


async def seed_pilot(session: AsyncSession) -> None:
    """Create pilot business, services, and schedule.

    Idempotent -- if the business already exists (by email), the
    function returns without creating anything.
    """
    result = await session.execute(
        select(Business).where(Business.email == PILOT_EMAIL)
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        logger.info("Pilot business already exists, skipping seed.")
        return

    business = Business(
        name="Peluquería Ejemplo",
        owner_name="María García",
        email=PILOT_EMAIL,
        password_hash=hash_password(PILOT_PASSWORD),
        is_active=True,
        reminder_hours=3,
    )
    session.add(business)
    await session.flush()  # populate business.id

    # -- Services --
    for name, duration, price in SERVICES:
        session.add(
            Service(
                business_id=business.id,
                name=name,
                duration_minutes=duration,
                price=price,
            )
        )

    # -- Schedule (Mon-Fri split shifts, Saturday single shift) --
    for day in range(5):  # 0=Monday .. 4=Friday
        for start, end in WEEKDAY_SHIFTS:
            session.add(
                Schedule(
                    business_id=business.id,
                    day_of_week=day,
                    start_time=start,
                    end_time=end,
                )
            )

    for start, end in SATURDAY_SHIFTS:
        session.add(
            Schedule(
                business_id=business.id,
                day_of_week=5,
                start_time=start,
                end_time=end,
            )
        )

    await session.commit()
    logger.info("Pilot business seeded: %s", PILOT_EMAIL)


async def main() -> None:
    """Entry point for ``python -m backend.scripts.seed_pilot``."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    async with async_session_factory() as session:
        await seed_pilot(session)


if __name__ == "__main__":
    asyncio.run(main())

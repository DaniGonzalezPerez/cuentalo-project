"""Seed script for test appointments with mock Telegram clients.

Assigns 5 mock clients (with telegram_ids) to existing today's appointments
that have no client. This lets you test:
- Dashboard: cancel all appointments for a day and notify clients via Telegram
- Bot: reschedule a booking to a different hour (atomic UPDATE, no duplicate)
- Bot: cancel a booking

Run with:
    docker compose exec api python -m backend.scripts.seed_test_appointments
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import async_session_factory
from backend.app.models.appointment import Appointment
from backend.app.models.business import Business
from backend.app.models.client import Client
from backend.app.models.service import Service

logger = logging.getLogger(__name__)

# Mock Telegram IDs (fake, not real users -- use these to filter in DB)
MOCK_CLIENTS = [
    {"name": "Carlos Test", "telegram_id": 900000001, "phone": "+34600000001"},
    {"name": "Ana Test", "telegram_id": 900000002, "phone": "+34600000002"},
    {"name": "Pedro Test", "telegram_id": 900000003, "phone": "+34600000003"},
    {"name": "Lucia Test", "telegram_id": 900000004, "phone": "+34600000004"},
    {"name": "Miguel Test", "telegram_id": 900000005, "phone": "+34600000005"},
]


async def seed_test_appointments(session: AsyncSession) -> None:
    """Create mock clients and assign them to today's confirmed appointments."""
    # Find the pilot business
    result = await session.execute(select(Business).limit(1))
    business = result.scalar_one_or_none()
    if business is None:
        logger.error("No business found. Run seed_pilot first.")
        return

    today = date.today()

    # --- Create clients ---
    clients = []
    for mock in MOCK_CLIENTS:
        result = await session.execute(
            select(Client).where(
                Client.business_id == business.id,
                Client.telegram_id == mock["telegram_id"],
            )
        )
        client = result.scalar_one_or_none()

        if client is None:
            client = Client(
                business_id=business.id,
                name=mock["name"],
                telegram_id=mock["telegram_id"],
                phone=mock["phone"],
            )
            session.add(client)
            await session.flush()
            logger.info("Created client: %s (telegram_id=%d)", mock["name"], mock["telegram_id"])
        else:
            logger.info("Client exists: %s (telegram_id=%d)", mock["name"], mock["telegram_id"])
        clients.append(client)

    # --- Find today's confirmed appointments without a client ---
    result = await session.execute(
        select(Appointment)
        .where(
            Appointment.business_id == business.id,
            Appointment.status == "confirmed",
            Appointment.client_id.is_(None),
            Appointment.start_at >= datetime.combine(today, time(0, 0), tzinfo=timezone.utc),
            Appointment.start_at < datetime.combine(today + timedelta(days=1), time(0, 0), tzinfo=timezone.utc),
        )
        .order_by(Appointment.start_at)
    )
    unassigned = list(result.scalars().all())
    logger.info("Found %d unassigned appointments for today.", len(unassigned))

    # Assign clients to unassigned appointments (round-robin)
    assigned_count = 0
    for i, appt in enumerate(unassigned):
        client = clients[i % len(clients)]
        appt.client_id = client.id
        assigned_count += 1
        logger.info(
            "  Assigned %s -> appointment %s at %s",
            client.name, str(appt.id)[:8], appt.start_at.strftime("%H:%M"),
        )

    # If there are fewer than 5 unassigned, also check if we need to create
    # new appointments in empty afternoon slots for remaining clients
    if assigned_count < len(clients):
        # Get a service
        result = await session.execute(
            select(Service)
            .where(Service.business_id == business.id, Service.is_active.is_(True))
            .limit(1)
        )
        svc = result.scalar_one_or_none()
        if svc:
            # Try slots at 17:30, 18:00, 18:30, 19:00 for unassigned clients
            extra_times = [time(17, 30), time(18, 0), time(18, 30), time(19, 0)]
            for idx in range(assigned_count, len(clients)):
                if idx - assigned_count >= len(extra_times):
                    break
                client = clients[idx]
                slot_time = extra_times[idx - assigned_count]
                start_at = datetime.combine(today, slot_time, tzinfo=timezone.utc)
                end_at = start_at + timedelta(minutes=svc.duration_minutes)

                # Check no overlap
                result = await session.execute(
                    select(Appointment).where(
                        and_(
                            Appointment.business_id == business.id,
                            Appointment.status == "confirmed",
                            Appointment.start_at < end_at,
                            Appointment.end_at > start_at,
                        )
                    )
                )
                if result.scalar_one_or_none() is not None:
                    logger.info("  Slot %s overlaps, skipping for %s.", slot_time, client.name)
                    continue

                appt = Appointment(
                    business_id=business.id,
                    client_id=client.id,
                    service_id=svc.id,
                    start_at=start_at,
                    end_at=end_at,
                    status="confirmed",
                    source="telegram",
                )
                session.add(appt)
                assigned_count += 1
                logger.info(
                    "  Created new appointment: %s -> %s at %s",
                    client.name, svc.name, slot_time.strftime("%H:%M"),
                )

    await session.commit()
    logger.info("Done. %d clients assigned/created.", assigned_count)

    # --- Print final summary ---
    result = await session.execute(
        select(Appointment)
        .where(
            Appointment.business_id == business.id,
            Appointment.status == "confirmed",
            Appointment.start_at >= datetime.combine(today, time(0, 0), tzinfo=timezone.utc),
            Appointment.start_at < datetime.combine(today + timedelta(days=1), time(0, 0), tzinfo=timezone.utc),
        )
        .order_by(Appointment.start_at)
    )
    confirmed = list(result.scalars().all())
    print(f"\n{'='*60}")
    print(f"TODAY'S CONFIRMED APPOINTMENTS ({len(confirmed)})")
    print(f"{'='*60}")
    print(f"{'Time':8} {'Status':12} {'Client ID':12} {'Appt ID':12}")
    print(f"{'-'*60}")
    for appt in confirmed:
        cid = str(appt.client_id)[:8] if appt.client_id else "None"
        print(
            f"{appt.start_at.strftime('%H:%M'):8} {appt.status:12} {cid:12} {str(appt.id)[:8]:12}"
        )
    print(f"{'='*60}")


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    async with async_session_factory() as session:
        await seed_test_appointments(session)


if __name__ == "__main__":
    asyncio.run(main())

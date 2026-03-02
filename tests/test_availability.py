"""
TDD tests for TASK-5: Availability algorithm (unit tests).

RED phase -- these tests call get_available_slots directly against the DB.
They should fail until the availability service is implemented.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone

import pytest

from backend.app.models.appointment import Appointment
from backend.app.models.schedule import Schedule
from backend.app.models.service import Service
from tests.conftest import TEST_BUSINESS_ID, test_session_factory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SERVICE_ID = uuid.uuid4()
MONDAY = date(2025, 1, 6)  # Known Monday


async def seed_service(
    duration_minutes: int = 30,
    is_active: bool = True,
    service_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Seed a service and return its id."""
    sid = service_id or SERVICE_ID
    async with test_session_factory() as session:
        session.add(
            Service(
                id=sid,
                business_id=TEST_BUSINESS_ID,
                name="Haircut",
                duration_minutes=duration_minutes,
                is_active=is_active,
            )
        )
        await session.commit()
    return sid


async def seed_schedule(
    day_of_week: int,
    start_time: time,
    end_time: time,
) -> None:
    """Seed a schedule block."""
    async with test_session_factory() as session:
        session.add(
            Schedule(
                business_id=TEST_BUSINESS_ID,
                day_of_week=day_of_week,
                start_time=start_time,
                end_time=end_time,
            )
        )
        await session.commit()


async def seed_appointment(
    start_at: datetime,
    end_at: datetime,
    service_id: uuid.UUID | None = None,
    status: str = "confirmed",
) -> None:
    """Seed an appointment."""
    async with test_session_factory() as session:
        session.add(
            Appointment(
                business_id=TEST_BUSINESS_ID,
                service_id=service_id or SERVICE_ID,
                start_at=start_at,
                end_at=end_at,
                status=status,
                source="manual",
            )
        )
        await session.commit()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestGetAvailableSlots:
    """Unit tests for the availability algorithm."""

    @pytest.mark.asyncio
    async def test_closed_day_returns_empty(self):
        """No schedule for Monday -> empty slots."""
        from backend.app.services.availability import get_available_slots

        await seed_service()
        # No schedule seeded for Monday (day_of_week=0)
        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, SERVICE_ID
            )
        assert slots == []

    @pytest.mark.asyncio
    async def test_no_bookings_returns_all_slots(self):
        """
        Schedule 09:00-11:00, 30-min service, no bookings.
        Should return slots at 15-min intervals: 09:00, 09:15, 09:30, ...
        Last valid start: 10:30 (10:30+30=11:00).
        That's (10:30 - 09:00) / 15min + 1 = 7 slots.
        """
        from backend.app.services.availability import get_available_slots

        await seed_service(duration_minutes=30)
        await seed_schedule(0, time(9, 0), time(11, 0))

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, SERVICE_ID
            )

        assert len(slots) == 7
        assert slots[0] == {"start": "09:00", "end": "09:30"}
        assert slots[1] == {"start": "09:15", "end": "09:45"}
        assert slots[-1] == {"start": "10:30", "end": "11:00"}

    @pytest.mark.asyncio
    async def test_booking_removes_overlapping_slots(self):
        """
        Schedule 09:00-11:00, 30-min service.
        Existing confirmed appointment 09:30-10:00.
        Slots that overlap [09:30, 10:00):
          - 09:15 [09:15, 09:45) overlaps
          - 09:30 [09:30, 10:00) overlaps
          - 09:45 [09:45, 10:15) overlaps
        Available: 09:00, 10:00, 10:15, 10:30 -> 4 slots.
        """
        from backend.app.services.availability import get_available_slots

        await seed_service(duration_minutes=30)
        await seed_schedule(0, time(9, 0), time(11, 0))
        await seed_appointment(
            start_at=datetime(2025, 1, 6, 9, 30, tzinfo=timezone.utc),
            end_at=datetime(2025, 1, 6, 10, 0, tzinfo=timezone.utc),
        )

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, SERVICE_ID
            )

        starts = [s["start"] for s in slots]
        assert "09:00" in starts
        assert "09:15" not in starts
        assert "09:30" not in starts
        assert "09:45" not in starts
        assert "10:00" in starts
        assert "10:15" in starts
        assert "10:30" in starts
        assert len(slots) == 4

    @pytest.mark.asyncio
    async def test_fully_booked_returns_empty(self):
        """
        Schedule 09:00-10:00, 60-min service.
        One slot possible: 09:00-10:00. Book it -> empty.
        """
        from backend.app.services.availability import get_available_slots

        await seed_service(duration_minutes=60)
        await seed_schedule(0, time(9, 0), time(10, 0))
        await seed_appointment(
            start_at=datetime(2025, 1, 6, 9, 0, tzinfo=timezone.utc),
            end_at=datetime(2025, 1, 6, 10, 0, tzinfo=timezone.utc),
        )

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, SERVICE_ID
            )

        assert slots == []

    @pytest.mark.asyncio
    async def test_inactive_service_returns_empty(self):
        """Inactive service should return no slots."""
        from backend.app.services.availability import get_available_slots

        inactive_id = uuid.uuid4()
        await seed_service(is_active=False, service_id=inactive_id)
        await seed_schedule(0, time(9, 0), time(17, 0))

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, inactive_id
            )

        assert slots == []

    @pytest.mark.asyncio
    async def test_nonexistent_service_returns_empty(self):
        """Non-existent service_id should return empty."""
        from backend.app.services.availability import get_available_slots

        await seed_schedule(0, time(9, 0), time(17, 0))

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, uuid.uuid4()
            )

        assert slots == []

    @pytest.mark.asyncio
    async def test_multiple_schedule_blocks(self):
        """
        Morning 09:00-10:00 + Afternoon 14:00-15:00, 30-min service.
        Morning slots: 09:00, 09:15, 09:30 -> 3 slots.
        Afternoon slots: 14:00, 14:15, 14:30 -> 3 slots.
        Total: 6 slots.
        """
        from backend.app.services.availability import get_available_slots

        await seed_service(duration_minutes=30)
        await seed_schedule(0, time(9, 0), time(10, 0))
        await seed_schedule(0, time(14, 0), time(15, 0))

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, SERVICE_ID
            )

        assert len(slots) == 6
        assert slots[0]["start"] == "09:00"
        assert slots[2]["start"] == "09:30"
        assert slots[3]["start"] == "14:00"
        assert slots[5]["start"] == "14:30"

    @pytest.mark.asyncio
    async def test_cancelled_appointment_does_not_block(self):
        """
        Cancelled appointments should not block slots.
        Schedule 09:00-10:00, 30-min service.
        Cancelled appointment at 09:00-09:30 -> slot still available.
        """
        from backend.app.services.availability import get_available_slots

        await seed_service(duration_minutes=30)
        await seed_schedule(0, time(9, 0), time(10, 0))
        await seed_appointment(
            start_at=datetime(2025, 1, 6, 9, 0, tzinfo=timezone.utc),
            end_at=datetime(2025, 1, 6, 9, 30, tzinfo=timezone.utc),
            status="cancelled",
        )

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, SERVICE_ID
            )

        starts = [s["start"] for s in slots]
        assert "09:00" in starts
        assert len(slots) == 3

    @pytest.mark.asyncio
    async def test_15_min_service_in_1_hour_block(self):
        """
        Schedule 09:00-10:00, 15-min service.
        Slots: 09:00, 09:15, 09:30, 09:45 -> 4 slots.
        Last start: 09:45 (09:45+15=10:00).
        """
        from backend.app.services.availability import get_available_slots

        await seed_service(duration_minutes=15)
        await seed_schedule(0, time(9, 0), time(10, 0))

        async with test_session_factory() as session:
            slots = await get_available_slots(
                session, TEST_BUSINESS_ID, MONDAY, SERVICE_ID
            )

        assert len(slots) == 4
        assert slots[0] == {"start": "09:00", "end": "09:15"}
        assert slots[-1] == {"start": "09:45", "end": "10:00"}

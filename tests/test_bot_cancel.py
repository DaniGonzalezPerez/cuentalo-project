"""
TDD tests for TASK-8: /cancelar handler business logic.

RED phase -- tests for get_upcoming_appointments used by the cancel flow.
"""
from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta, timezone

import pytest

from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.service import Service
from tests.conftest import TEST_BUSINESS_ID, test_session_factory

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TELEGRAM_ID = 111222333
SERVICE_ID = uuid.uuid4()


async def seed_service(
    service_id: uuid.UUID | None = None,
    name: str = "Corte",
    duration_minutes: int = 30,
) -> uuid.UUID:
    sid = service_id or SERVICE_ID
    async with test_session_factory() as session:
        session.add(
            Service(
                id=sid,
                business_id=TEST_BUSINESS_ID,
                name=name,
                duration_minutes=duration_minutes,
                is_active=True,
            )
        )
        await session.commit()
    return sid


async def seed_client(
    telegram_id: int = TELEGRAM_ID,
    name: str = "Maria",
    client_id: uuid.UUID | None = None,
) -> uuid.UUID:
    cid = client_id or uuid.uuid4()
    async with test_session_factory() as session:
        session.add(
            Client(
                id=cid,
                business_id=TEST_BUSINESS_ID,
                telegram_id=telegram_id,
                name=name,
            )
        )
        await session.commit()
    return cid


async def seed_appointment(
    client_id: uuid.UUID,
    service_id: uuid.UUID,
    start_at: datetime,
    end_at: datetime,
    status: str = "confirmed",
) -> uuid.UUID:
    appt_id = uuid.uuid4()
    async with test_session_factory() as session:
        session.add(
            Appointment(
                id=appt_id,
                business_id=TEST_BUSINESS_ID,
                client_id=client_id,
                service_id=service_id,
                start_at=start_at,
                end_at=end_at,
                status=status,
                source="telegram",
            )
        )
        await session.commit()
    return appt_id


# ---------------------------------------------------------------------------
# Tests: get_upcoming_appointments
# ---------------------------------------------------------------------------


class TestGetUpcomingAppointments:
    """Tests for querying upcoming confirmed appointments."""

    @pytest.mark.asyncio
    async def test_returns_future_confirmed_appointments(self):
        """
        GIVEN a client with a confirmed appointment in the future
        WHEN get_upcoming_appointments is called
        THEN the appointment is returned.
        """
        from backend.app.bot.handlers.cancel import get_upcoming_appointments

        client_id = await seed_client()
        sid = await seed_service()
        future = datetime.now(timezone.utc) + timedelta(days=1)
        await seed_appointment(client_id, sid, future, future + timedelta(minutes=30))

        async with test_session_factory() as session:
            appointments = await get_upcoming_appointments(
                session, TELEGRAM_ID, TEST_BUSINESS_ID
            )

        assert len(appointments) == 1
        assert appointments[0].status == "confirmed"

    @pytest.mark.asyncio
    async def test_excludes_cancelled_appointments(self):
        """
        GIVEN a client with a cancelled future appointment
        WHEN get_upcoming_appointments is called
        THEN the cancelled appointment is NOT returned.
        """
        from backend.app.bot.handlers.cancel import get_upcoming_appointments

        client_id = await seed_client()
        sid = await seed_service()
        future = datetime.now(timezone.utc) + timedelta(days=1)
        await seed_appointment(
            client_id, sid, future, future + timedelta(minutes=30), status="cancelled"
        )

        async with test_session_factory() as session:
            appointments = await get_upcoming_appointments(
                session, TELEGRAM_ID, TEST_BUSINESS_ID
            )

        assert len(appointments) == 0

    @pytest.mark.asyncio
    async def test_excludes_past_appointments(self):
        """
        GIVEN a client with a confirmed appointment in the past
        WHEN get_upcoming_appointments is called
        THEN the past appointment is NOT returned.
        """
        from backend.app.bot.handlers.cancel import get_upcoming_appointments

        client_id = await seed_client()
        sid = await seed_service()
        past = datetime.now(timezone.utc) - timedelta(days=1)
        await seed_appointment(
            client_id, sid, past, past + timedelta(minutes=30)
        )

        async with test_session_factory() as session:
            appointments = await get_upcoming_appointments(
                session, TELEGRAM_ID, TEST_BUSINESS_ID
            )

        assert len(appointments) == 0

    @pytest.mark.asyncio
    async def test_returns_empty_for_new_client(self):
        """
        GIVEN a telegram_id that has no client record
        WHEN get_upcoming_appointments is called
        THEN an empty list is returned.
        """
        from backend.app.bot.handlers.cancel import get_upcoming_appointments

        async with test_session_factory() as session:
            appointments = await get_upcoming_appointments(
                session, 999999999, TEST_BUSINESS_ID
            )

        assert appointments == []

    @pytest.mark.asyncio
    async def test_returns_sorted_by_start_at(self):
        """
        GIVEN a client with multiple future confirmed appointments
        WHEN get_upcoming_appointments is called
        THEN they are sorted by start_at ascending.
        """
        from backend.app.bot.handlers.cancel import get_upcoming_appointments

        client_id = await seed_client()
        sid = await seed_service()
        now = datetime.now(timezone.utc)

        # Seed appointments out of order
        later = now + timedelta(days=3)
        sooner = now + timedelta(days=1)
        await seed_appointment(client_id, sid, later, later + timedelta(minutes=30))
        await seed_appointment(client_id, sid, sooner, sooner + timedelta(minutes=30))

        async with test_session_factory() as session:
            appointments = await get_upcoming_appointments(
                session, TELEGRAM_ID, TEST_BUSINESS_ID
            )

        assert len(appointments) == 2
        assert appointments[0].start_at < appointments[1].start_at

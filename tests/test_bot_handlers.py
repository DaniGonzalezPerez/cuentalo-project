"""
TDD tests for TASK-7: Telegram bot handler business logic.

RED phase -- these tests validate the extracted DB functions used by
the /start and /reservar handlers.
They should fail until the handler modules are implemented.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone

import pytest

from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.schedule import Schedule
from backend.app.models.service import Service
from tests.conftest import TEST_BUSINESS_ID, test_session_factory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TELEGRAM_ID = 123456789
SERVICE_ID = uuid.uuid4()
MONDAY = date(2025, 1, 6)  # Known Monday


async def seed_service(
    service_id: uuid.UUID | None = None,
    name: str = "Corte",
    duration_minutes: int = 30,
    is_active: bool = True,
) -> uuid.UUID:
    """Seed a service and return its id."""
    sid = service_id or SERVICE_ID
    async with test_session_factory() as session:
        session.add(
            Service(
                id=sid,
                business_id=TEST_BUSINESS_ID,
                name=name,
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


async def seed_client(
    telegram_id: int = TELEGRAM_ID,
    name: str = "Maria",
    client_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Seed a client and return id."""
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
) -> None:
    """Seed an appointment."""
    async with test_session_factory() as session:
        session.add(
            Appointment(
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


# ---------------------------------------------------------------------------
# Tests: get_or_create_client
# ---------------------------------------------------------------------------


class TestGetOrCreateClient:
    """Tests for the client registration logic."""

    @pytest.mark.asyncio
    async def test_new_telegram_id_creates_client(self):
        """
        GIVEN a telegram_id not in the DB
        WHEN get_or_create_client is called with a name
        THEN a new Client is created and is_new=True.
        """
        from backend.app.bot.handlers.start import get_or_create_client

        async with test_session_factory() as session:
            client, is_new = await get_or_create_client(
                session, TELEGRAM_ID, TEST_BUSINESS_ID, name="Maria"
            )
            await session.commit()

        assert is_new is True
        assert client.name == "Maria"
        assert client.telegram_id == TELEGRAM_ID
        assert client.business_id == TEST_BUSINESS_ID

    @pytest.mark.asyncio
    async def test_existing_telegram_id_returns_existing(self):
        """
        GIVEN a telegram_id already in the DB
        WHEN get_or_create_client is called
        THEN the existing Client is returned and is_new=False.
        """
        from backend.app.bot.handlers.start import get_or_create_client

        existing_id = await seed_client(telegram_id=TELEGRAM_ID, name="Maria")

        async with test_session_factory() as session:
            client, is_new = await get_or_create_client(
                session, TELEGRAM_ID, TEST_BUSINESS_ID
            )

        assert is_new is False
        assert client.id == existing_id
        assert client.name == "Maria"

    @pytest.mark.asyncio
    async def test_new_client_without_name_returns_is_new(self):
        """
        GIVEN a telegram_id not in the DB
        WHEN get_or_create_client is called without a name
        THEN is_new=True and client is None (caller must ask for name).
        """
        from backend.app.bot.handlers.start import get_or_create_client

        async with test_session_factory() as session:
            client, is_new = await get_or_create_client(
                session, TELEGRAM_ID, TEST_BUSINESS_ID
            )

        assert is_new is True
        assert client is None

    @pytest.mark.asyncio
    async def test_client_created_with_correct_business_id(self):
        """Client must be linked to the correct business."""
        from backend.app.bot.handlers.start import get_or_create_client

        async with test_session_factory() as session:
            client, _ = await get_or_create_client(
                session, TELEGRAM_ID, TEST_BUSINESS_ID, name="Carlos"
            )
            await session.commit()

        assert client.business_id == TEST_BUSINESS_ID


# ---------------------------------------------------------------------------
# Tests: get_active_services
# ---------------------------------------------------------------------------


class TestGetActiveServices:
    """Tests for active service listing."""

    @pytest.mark.asyncio
    async def test_returns_only_active_services(self):
        """Only services with is_active=True are returned."""
        from backend.app.bot.handlers.booking import get_active_services

        await seed_service(service_id=uuid.uuid4(), name="Corte", is_active=True)
        await seed_service(service_id=uuid.uuid4(), name="Tinte", is_active=False)

        async with test_session_factory() as session:
            services = await get_active_services(session, TEST_BUSINESS_ID)

        assert len(services) == 1
        assert services[0].name == "Corte"

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_services(self):
        """No services -> empty list."""
        from backend.app.bot.handlers.booking import get_active_services

        async with test_session_factory() as session:
            services = await get_active_services(session, TEST_BUSINESS_ID)

        assert services == []

    @pytest.mark.asyncio
    async def test_filters_by_business_id(self):
        """Only services for the given business are returned."""
        from backend.app.bot.handlers.booking import get_active_services
        from tests.conftest import OTHER_BUSINESS_ID

        await seed_service(name="Corte")

        # Add service for other business
        async with test_session_factory() as session:
            session.add(
                Service(
                    id=uuid.uuid4(),
                    business_id=OTHER_BUSINESS_ID,
                    name="Other Service",
                    duration_minutes=30,
                    is_active=True,
                )
            )
            await session.commit()

        async with test_session_factory() as session:
            services = await get_active_services(session, TEST_BUSINESS_ID)

        names = [s.name for s in services]
        assert "Corte" in names
        assert "Other Service" not in names


# ---------------------------------------------------------------------------
# Tests: get_dates_with_availability
# ---------------------------------------------------------------------------


class TestGetDatesWithAvailability:
    """Tests for date availability checking."""

    @pytest.mark.asyncio
    async def test_returns_dates_with_slot_counts(self):
        """
        GIVEN schedule for Monday 09:00-11:00 and a 30min service
        WHEN checking next 7 days starting from a Monday
        THEN Monday appears with correct slot count.
        """
        from backend.app.bot.handlers.booking import get_dates_with_availability

        await seed_service(duration_minutes=30)
        await seed_schedule(0, time(9, 0), time(11, 0))  # Monday

        async with test_session_factory() as session:
            dates = await get_dates_with_availability(
                session, TEST_BUSINESS_ID, SERVICE_ID, start_date=MONDAY, days=7
            )

        # Should have Monday with 7 slots
        assert len(dates) >= 1
        monday_entry = [d for d in dates if d[0] == MONDAY]
        assert len(monday_entry) == 1
        assert monday_entry[0][1] == 7  # 7 slots for 30min in 2h window

    @pytest.mark.asyncio
    async def test_excludes_days_with_zero_slots(self):
        """Days with no schedule or fully booked -> not in result."""
        from backend.app.bot.handlers.booking import get_dates_with_availability

        await seed_service(duration_minutes=30)
        await seed_schedule(0, time(9, 0), time(11, 0))  # Monday only

        async with test_session_factory() as session:
            dates = await get_dates_with_availability(
                session, TEST_BUSINESS_ID, SERVICE_ID, start_date=MONDAY, days=7
            )

        # Only Monday should appear (day_of_week=0)
        result_days = [d[0].weekday() for d in dates]
        assert all(dow == 0 for dow in result_days)

    @pytest.mark.asyncio
    async def test_returns_empty_for_no_schedule(self):
        """No schedule at all -> empty list."""
        from backend.app.bot.handlers.booking import get_dates_with_availability

        await seed_service(duration_minutes=30)

        async with test_session_factory() as session:
            dates = await get_dates_with_availability(
                session, TEST_BUSINESS_ID, SERVICE_ID, start_date=MONDAY, days=7
            )

        assert dates == []


# ---------------------------------------------------------------------------
# Tests: check_daily_booking_limit
# ---------------------------------------------------------------------------


class TestCheckDailyBookingLimit:
    """Tests for anti-spam daily booking limit."""

    @pytest.mark.asyncio
    async def test_client_with_zero_bookings_can_book(self):
        """Client with no bookings today -> can book."""
        from backend.app.bot.handlers.booking import check_daily_booking_limit

        client_id = await seed_client()
        await seed_service()

        async with test_session_factory() as session:
            can_book = await check_daily_booking_limit(
                session, client_id, TEST_BUSINESS_ID, MONDAY, max_bookings=3
            )

        assert can_book is True

    @pytest.mark.asyncio
    async def test_client_with_two_bookings_can_book(self):
        """Client with 2 bookings today -> can still book (limit is 3)."""
        from backend.app.bot.handlers.booking import check_daily_booking_limit

        client_id = await seed_client()
        sid = await seed_service()

        for i in range(2):
            await seed_appointment(
                client_id=client_id,
                service_id=sid,
                start_at=datetime(2025, 1, 6, 9 + i, 0, tzinfo=timezone.utc),
                end_at=datetime(2025, 1, 6, 9 + i, 30, tzinfo=timezone.utc),
            )

        async with test_session_factory() as session:
            can_book = await check_daily_booking_limit(
                session, client_id, TEST_BUSINESS_ID, MONDAY, max_bookings=3
            )

        assert can_book is True

    @pytest.mark.asyncio
    async def test_client_with_three_bookings_cannot_book(self):
        """Client with 3 confirmed bookings today -> rejected."""
        from backend.app.bot.handlers.booking import check_daily_booking_limit

        client_id = await seed_client()
        sid = await seed_service()

        for i in range(3):
            await seed_appointment(
                client_id=client_id,
                service_id=sid,
                start_at=datetime(2025, 1, 6, 9 + i, 0, tzinfo=timezone.utc),
                end_at=datetime(2025, 1, 6, 9 + i, 30, tzinfo=timezone.utc),
            )

        async with test_session_factory() as session:
            can_book = await check_daily_booking_limit(
                session, client_id, TEST_BUSINESS_ID, MONDAY, max_bookings=3
            )

        assert can_book is False

    @pytest.mark.asyncio
    async def test_cancelled_bookings_do_not_count(self):
        """Cancelled appointments should not count towards the limit."""
        from backend.app.bot.handlers.booking import check_daily_booking_limit

        client_id = await seed_client()
        sid = await seed_service()

        for i in range(3):
            await seed_appointment(
                client_id=client_id,
                service_id=sid,
                start_at=datetime(2025, 1, 6, 9 + i, 0, tzinfo=timezone.utc),
                end_at=datetime(2025, 1, 6, 9 + i, 30, tzinfo=timezone.utc),
                status="cancelled",
            )

        async with test_session_factory() as session:
            can_book = await check_daily_booking_limit(
                session, client_id, TEST_BUSINESS_ID, MONDAY, max_bookings=3
            )

        assert can_book is True

    @pytest.mark.asyncio
    async def test_bookings_on_different_day_dont_count(self):
        """Bookings on a different date should not affect today's limit."""
        from backend.app.bot.handlers.booking import check_daily_booking_limit

        client_id = await seed_client()
        sid = await seed_service()

        # Bookings on Tuesday, not Monday
        for i in range(3):
            await seed_appointment(
                client_id=client_id,
                service_id=sid,
                start_at=datetime(2025, 1, 7, 9 + i, 0, tzinfo=timezone.utc),
                end_at=datetime(2025, 1, 7, 9 + i, 30, tzinfo=timezone.utc),
            )

        async with test_session_factory() as session:
            can_book = await check_daily_booking_limit(
                session, client_id, TEST_BUSINESS_ID, MONDAY, max_bookings=3
            )

        assert can_book is True

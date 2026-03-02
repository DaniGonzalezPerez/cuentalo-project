"""Tests for the pilot hairdresser seed script.

Verifies that seed_pilot creates the correct business, services,
and schedule entries, and that it is idempotent.
"""
from __future__ import annotations

from datetime import time
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.core.database import Base
from backend.app.core.security import verify_password
from backend.app.models.business import Business
from backend.app.models.schedule import Schedule
from backend.app.models.service import Service
from backend.scripts.seed_pilot import seed_pilot

# ---------------------------------------------------------------------------
# Test database (isolated from conftest to avoid the auto-seeded business)
# ---------------------------------------------------------------------------

SEED_TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

seed_engine = create_async_engine(SEED_TEST_DB_URL, echo=False)
seed_session_factory = async_sessionmaker(
    seed_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest_asyncio.fixture
async def seed_session() -> AsyncSession:
    """Provide a clean database session for seed tests."""
    async with seed_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with seed_session_factory() as session:
        yield session

    async with seed_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

PILOT_EMAIL = "maria@cuadralo.com"
PILOT_PASSWORD = "pilot2024!"


class TestSeedPilotBusiness:
    """Business creation tests."""

    @pytest.mark.asyncio
    async def test_creates_business_with_correct_email(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        result = await seed_session.execute(
            select(Business).where(Business.email == PILOT_EMAIL)
        )
        business = result.scalar_one_or_none()

        assert business is not None
        assert business.email == PILOT_EMAIL

    @pytest.mark.asyncio
    async def test_creates_business_with_correct_name(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        result = await seed_session.execute(
            select(Business).where(Business.email == PILOT_EMAIL)
        )
        business = result.scalar_one()

        assert business.name == "Peluquería Ejemplo"
        assert business.owner_name == "María García"

    @pytest.mark.asyncio
    async def test_business_password_is_hashed(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        result = await seed_session.execute(
            select(Business).where(Business.email == PILOT_EMAIL)
        )
        business = result.scalar_one()

        assert business.password_hash != PILOT_PASSWORD
        assert verify_password(PILOT_PASSWORD, business.password_hash)

    @pytest.mark.asyncio
    async def test_business_is_active_with_reminder(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        result = await seed_session.execute(
            select(Business).where(Business.email == PILOT_EMAIL)
        )
        business = result.scalar_one()

        assert business.is_active is True
        assert business.reminder_hours == 3


class TestSeedPilotServices:
    """Service creation tests."""

    @pytest.mark.asyncio
    async def test_creates_eight_services(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        result = await seed_session.execute(select(Service))
        services = result.scalars().all()

        assert len(services) == 8

    @pytest.mark.asyncio
    async def test_services_linked_to_business(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        biz_result = await seed_session.execute(
            select(Business).where(Business.email == PILOT_EMAIL)
        )
        business = biz_result.scalar_one()

        svc_result = await seed_session.execute(select(Service))
        services = svc_result.scalars().all()

        for svc in services:
            assert svc.business_id == business.id

    @pytest.mark.asyncio
    async def test_service_details(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        result = await seed_session.execute(select(Service))
        services = {s.name: s for s in result.scalars().all()}

        expected = {
            "Corte de pelo": (30, Decimal("15.00")),
            "Corte y peinado": (45, Decimal("20.00")),
            "Tinte": (90, Decimal("45.00")),
            "Mechas": (120, Decimal("65.00")),
            "Peinado especial": (60, Decimal("30.00")),
            "Lavado y secado": (30, Decimal("12.00")),
            "Barba": (20, Decimal("10.00")),
            "Corte infantil": (20, Decimal("10.00")),
        }

        for name, (duration, price) in expected.items():
            assert name in services, f"Service '{name}' not found"
            assert services[name].duration_minutes == duration
            assert services[name].price == price


class TestSeedPilotSchedule:
    """Schedule creation tests."""

    @pytest.mark.asyncio
    async def test_creates_schedule_entries(
        self, seed_session: AsyncSession
    ) -> None:
        """Mon-Fri have 2 entries (split shift), Sat has 1 = 11 total."""
        await seed_pilot(seed_session)

        result = await seed_session.execute(select(Schedule))
        schedules = result.scalars().all()

        assert len(schedules) == 11

    @pytest.mark.asyncio
    async def test_weekday_split_shifts(
        self, seed_session: AsyncSession
    ) -> None:
        """Monday-Friday: 09:00-13:30 and 16:00-20:00."""
        await seed_pilot(seed_session)

        result = await seed_session.execute(
            select(Schedule).where(Schedule.day_of_week == 0)  # Monday
        )
        monday_slots = result.scalars().all()

        assert len(monday_slots) == 2

        slots_sorted = sorted(monday_slots, key=lambda s: s.start_time)
        assert slots_sorted[0].start_time == time(9, 0)
        assert slots_sorted[0].end_time == time(13, 30)
        assert slots_sorted[1].start_time == time(16, 0)
        assert slots_sorted[1].end_time == time(20, 0)

    @pytest.mark.asyncio
    async def test_saturday_single_shift(
        self, seed_session: AsyncSession
    ) -> None:
        """Saturday: 09:00-14:00."""
        await seed_pilot(seed_session)

        result = await seed_session.execute(
            select(Schedule).where(Schedule.day_of_week == 5)  # Saturday
        )
        saturday_slots = result.scalars().all()

        assert len(saturday_slots) == 1
        assert saturday_slots[0].start_time == time(9, 0)
        assert saturday_slots[0].end_time == time(14, 0)

    @pytest.mark.asyncio
    async def test_no_sunday_schedule(
        self, seed_session: AsyncSession
    ) -> None:
        """Sunday: closed (no entry)."""
        await seed_pilot(seed_session)

        result = await seed_session.execute(
            select(Schedule).where(Schedule.day_of_week == 6)  # Sunday
        )
        sunday_slots = result.scalars().all()

        assert len(sunday_slots) == 0

    @pytest.mark.asyncio
    async def test_schedules_linked_to_business(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)

        biz_result = await seed_session.execute(
            select(Business).where(Business.email == PILOT_EMAIL)
        )
        business = biz_result.scalar_one()

        sched_result = await seed_session.execute(select(Schedule))
        schedules = sched_result.scalars().all()

        for sched in schedules:
            assert sched.business_id == business.id


class TestSeedPilotIdempotency:
    """Running the seed twice must not duplicate data."""

    @pytest.mark.asyncio
    async def test_idempotent_no_duplicate_business(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)
        await seed_pilot(seed_session)

        result = await seed_session.execute(select(Business))
        businesses = result.scalars().all()

        assert len(businesses) == 1

    @pytest.mark.asyncio
    async def test_idempotent_no_duplicate_services(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)
        await seed_pilot(seed_session)

        result = await seed_session.execute(select(Service))
        services = result.scalars().all()

        assert len(services) == 8

    @pytest.mark.asyncio
    async def test_idempotent_no_duplicate_schedules(
        self, seed_session: AsyncSession
    ) -> None:
        await seed_pilot(seed_session)
        await seed_pilot(seed_session)

        result = await seed_session.execute(select(Schedule))
        schedules = result.scalars().all()

        assert len(schedules) == 11

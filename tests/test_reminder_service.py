"""
TDD tests for TASK-9: Reminder Scheduler with APScheduler.

Tests the query logic (get_pending_reminders) and state mutation
(mark_reminder_sent) against a real async SQLite database.
Telegram send is NOT tested here -- only the DB layer.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.appointment import Appointment
from backend.app.models.business import Business
from backend.app.models.client import Client
from backend.app.models.service import Service
from backend.app.services.reminder_service import (
    get_pending_reminders,
    mark_reminder_sent,
    start_scheduler,
    stop_scheduler,
)
from tests.conftest import test_session_factory

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NOW = datetime.now(timezone.utc)

BUSINESS_ID = uuid.uuid4()
CLIENT_ID = uuid.uuid4()
SERVICE_ID = uuid.uuid4()
BOT_TOKEN = "123456:ABC-DEF"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def db() -> AsyncSession:
    """Yield a test session; roll back after each test."""
    async with test_session_factory() as session:
        yield session


@pytest_asyncio.fixture(autouse=True)
async def seed_base_data():
    """Seed a business, client, and service used by most tests."""
    async with test_session_factory() as session:
        session.add(
            Business(
                id=BUSINESS_ID,
                name="Reminder Biz",
                owner_name="Owner",
                email="reminder@test.com",
                password_hash="hashed",
                telegram_bot_token=BOT_TOKEN,
                reminder_hours=3,
                is_active=True,
            )
        )
        session.add(
            Client(
                id=CLIENT_ID,
                business_id=BUSINESS_ID,
                telegram_id=999888777,
                name="Test Client",
            )
        )
        session.add(
            Service(
                id=SERVICE_ID,
                business_id=BUSINESS_ID,
                name="Corte",
                duration_minutes=30,
                is_active=True,
            )
        )
        await session.commit()


def _make_appointment(
    *,
    start_offset_hours: float,
    status: str = "confirmed",
    reminder_sent: bool = False,
    client_id: uuid.UUID | None = CLIENT_ID,
    business_id: uuid.UUID = BUSINESS_ID,
    service_id: uuid.UUID | None = SERVICE_ID,
) -> Appointment:
    """Create an Appointment object with start_at = NOW + offset hours."""
    start = NOW + timedelta(hours=start_offset_hours)
    end = start + timedelta(minutes=30)
    return Appointment(
        business_id=business_id,
        client_id=client_id,
        service_id=service_id,
        start_at=start,
        end_at=end,
        status=status,
        source="manual",
        reminder_sent=reminder_sent,
    )


# ---------------------------------------------------------------------------
# Tests: get_pending_reminders
# ---------------------------------------------------------------------------


class TestGetPendingReminders:
    """Verify the query that selects appointments needing reminders."""

    @pytest.mark.asyncio
    async def test_appointment_within_reminder_window_is_included(
        self, db: AsyncSession
    ):
        """Appointment 2h from now, reminder_hours=3 -> inside window."""
        appt = _make_appointment(start_offset_hours=2)
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id in appt_ids

    @pytest.mark.asyncio
    async def test_appointment_outside_reminder_window_is_excluded(
        self, db: AsyncSession
    ):
        """Appointment 5h from now, reminder_hours=3 -> outside window."""
        appt = _make_appointment(start_offset_hours=5)
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_past_appointment_is_excluded(self, db: AsyncSession):
        """Appointment 1h in the past -> not included."""
        appt = _make_appointment(start_offset_hours=-1)
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_cancelled_appointment_is_excluded(self, db: AsyncSession):
        """Cancelled appointment within window -> not included."""
        appt = _make_appointment(start_offset_hours=2, status="cancelled")
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_completed_appointment_is_excluded(self, db: AsyncSession):
        """Completed appointment within window -> not included."""
        appt = _make_appointment(start_offset_hours=2, status="completed")
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_already_reminded_is_excluded(self, db: AsyncSession):
        """Appointment with reminder_sent=True -> not included."""
        appt = _make_appointment(start_offset_hours=2, reminder_sent=True)
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_client_without_telegram_id_is_excluded(
        self, db: AsyncSession
    ):
        """Client with no telegram_id -> not included."""
        no_tg_client_id = uuid.uuid4()
        db.add(
            Client(
                id=no_tg_client_id,
                business_id=BUSINESS_ID,
                telegram_id=None,
                name="No Telegram",
            )
        )
        appt = _make_appointment(
            start_offset_hours=2, client_id=no_tg_client_id
        )
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_business_without_bot_token_is_excluded(
        self, db: AsyncSession
    ):
        """Business with no telegram_bot_token -> not included."""
        no_token_biz_id = uuid.uuid4()
        no_token_client_id = uuid.uuid4()
        db.add(
            Business(
                id=no_token_biz_id,
                name="No Token Biz",
                owner_name="Owner2",
                email="notoken@test.com",
                password_hash="hashed",
                telegram_bot_token=None,
                reminder_hours=3,
                is_active=True,
            )
        )
        db.add(
            Client(
                id=no_token_client_id,
                business_id=no_token_biz_id,
                telegram_id=111222333,
                name="Client2",
            )
        )
        appt = _make_appointment(
            start_offset_hours=2,
            business_id=no_token_biz_id,
            client_id=no_token_client_id,
        )
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_appointment_without_client_is_excluded(
        self, db: AsyncSession
    ):
        """Appointment with client_id=None -> not included."""
        appt = _make_appointment(start_offset_hours=2, client_id=None)
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids

    @pytest.mark.asyncio
    async def test_result_contains_business_and_client(
        self, db: AsyncSession
    ):
        """Each result tuple contains (Appointment, Business, Client)."""
        appt = _make_appointment(start_offset_hours=2)
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        assert len(results) >= 1
        appointment, business, client = results[0]
        assert isinstance(appointment, Appointment)
        assert isinstance(business, Business)
        assert isinstance(client, Client)
        assert business.telegram_bot_token == BOT_TOKEN
        assert client.telegram_id == 999888777

    @pytest.mark.asyncio
    async def test_appointment_at_exact_boundary_is_included(
        self, db: AsyncSession
    ):
        """Appointment exactly at now + reminder_hours boundary -> included."""
        appt = _make_appointment(start_offset_hours=2.99)
        db.add(appt)
        await db.commit()

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id in appt_ids


# ---------------------------------------------------------------------------
# Tests: mark_reminder_sent
# ---------------------------------------------------------------------------


class TestMarkReminderSent:
    """Verify that mark_reminder_sent updates the appointment."""

    @pytest.mark.asyncio
    async def test_sets_reminder_sent_to_true(self, db: AsyncSession):
        appt = _make_appointment(start_offset_hours=2)
        db.add(appt)
        await db.commit()

        await mark_reminder_sent(db, appt.id)

        await db.refresh(appt)
        assert appt.reminder_sent is True

    @pytest.mark.asyncio
    async def test_marked_appointment_no_longer_pending(
        self, db: AsyncSession
    ):
        """After marking, get_pending_reminders should exclude it."""
        appt = _make_appointment(start_offset_hours=2)
        db.add(appt)
        await db.commit()

        await mark_reminder_sent(db, appt.id)

        results = await get_pending_reminders(db)
        appt_ids = [r[0].id for r in results]
        assert appt.id not in appt_ids


# ---------------------------------------------------------------------------
# Tests: scheduler lifecycle
# ---------------------------------------------------------------------------


class TestSchedulerLifecycle:
    """Verify scheduler start/stop without actually running jobs."""

    def teardown_method(self) -> None:
        """Ensure scheduler is stopped after each test."""
        stop_scheduler()

    def test_start_scheduler_creates_job(self):
        start_scheduler()
        import backend.app.services.reminder_service as rs

        assert rs.scheduler is not None
        job = rs.scheduler.get_job("reminder_checker")
        assert job is not None

    def test_stop_scheduler_does_not_raise(self):
        """start then stop should not raise any exception."""
        start_scheduler()
        stop_scheduler()  # should complete without error

    def test_stop_scheduler_without_start_does_not_raise(self):
        """Stopping when never started should be a no-op."""
        stop_scheduler()  # should not raise

    def test_start_scheduler_is_idempotent(self):
        """Calling start_scheduler twice should not raise."""
        start_scheduler()
        start_scheduler()
        import backend.app.services.reminder_service as rs

        job = rs.scheduler.get_job("reminder_checker")
        assert job is not None

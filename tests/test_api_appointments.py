"""
TDD tests for TASK-5: Appointments CRUD + availability API endpoints.

RED phase -- these integration tests exercise the HTTP API.
All should fail until endpoints are implemented.
"""
from __future__ import annotations

import uuid
from datetime import datetime, time, timezone

import pytest
from httpx import AsyncClient

from backend.app.models.schedule import Schedule
from backend.app.models.service import Service
from tests.conftest import (
    OTHER_BUSINESS_ID,
    OTHER_EMAIL,
    OTHER_PASSWORD,
    TEST_BUSINESS_ID,
    auth_header,
    login_as,
    test_session_factory,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

MONDAY_STR = "2025-01-06"
MONDAY_9AM = "2025-01-06T09:00:00Z"
MONDAY_930 = "2025-01-06T09:30:00Z"


async def seed_service_and_schedule(
    duration_minutes: int = 30,
) -> uuid.UUID:
    """Seed a service + Monday schedule 09:00-17:00 and return service_id."""
    service_id = uuid.uuid4()
    async with test_session_factory() as session:
        session.add(
            Service(
                id=service_id,
                business_id=TEST_BUSINESS_ID,
                name="Haircut",
                duration_minutes=duration_minutes,
                is_active=True,
            )
        )
        session.add(
            Schedule(
                business_id=TEST_BUSINESS_ID,
                day_of_week=0,  # Monday
                start_time=time(9, 0),
                end_time=time(17, 0),
            )
        )
        await session.commit()
    return service_id


async def create_appointment(
    client: AsyncClient,
    token: str,
    service_id: uuid.UUID,
    start_at: str = MONDAY_9AM,
    source: str = "manual",
    notes: str | None = None,
) -> dict:
    """Helper to POST an appointment and return the response."""
    body: dict = {
        "service_id": str(service_id),
        "start_at": start_at,
        "source": source,
    }
    if notes is not None:
        body["notes"] = notes
    resp = await client.post(
        f"/api/v1/business/{TEST_BUSINESS_ID}/appointments",
        json=body,
        headers=auth_header(token),
    )
    return resp


# ---------------------------------------------------------------------------
# POST /api/v1/business/{business_id}/appointments
# ---------------------------------------------------------------------------


class TestCreateAppointment:
    """Verify appointment creation endpoint."""

    @pytest.mark.asyncio
    async def test_create_appointment_returns_201(self, client: AsyncClient):
        token = await login_as(client)
        service_id = await seed_service_and_schedule()
        resp = await create_appointment(client, token, service_id)
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "confirmed"
        assert data["source"] == "manual"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_create_appointment_computes_end_at(self, client: AsyncClient):
        """end_at = start_at + service.duration_minutes."""
        token = await login_as(client)
        service_id = await seed_service_and_schedule(duration_minutes=30)
        resp = await create_appointment(client, token, service_id, start_at=MONDAY_9AM)
        assert resp.status_code == 201
        data = resp.json()
        # start_at=09:00, duration=30 -> end_at=09:30
        assert "09:30" in data["end_at"]

    @pytest.mark.asyncio
    async def test_create_appointment_overlap_returns_409(self, client: AsyncClient):
        """Two appointments at the same time should conflict."""
        token = await login_as(client)
        service_id = await seed_service_and_schedule(duration_minutes=30)
        resp1 = await create_appointment(client, token, service_id, start_at=MONDAY_9AM)
        assert resp1.status_code == 201

        resp2 = await create_appointment(client, token, service_id, start_at=MONDAY_9AM)
        assert resp2.status_code == 409

    @pytest.mark.asyncio
    async def test_create_appointment_partial_overlap_returns_409(
        self, client: AsyncClient
    ):
        """Overlapping by 15 minutes should also conflict."""
        token = await login_as(client)
        service_id = await seed_service_and_schedule(duration_minutes=30)
        # Book 09:00-09:30
        resp1 = await create_appointment(client, token, service_id, start_at=MONDAY_9AM)
        assert resp1.status_code == 201
        # Try 09:15-09:45 -> overlaps with 09:00-09:30
        resp2 = await create_appointment(
            client, token, service_id, start_at="2025-01-06T09:15:00Z"
        )
        assert resp2.status_code == 409

    @pytest.mark.asyncio
    async def test_create_appointment_adjacent_no_conflict(self, client: AsyncClient):
        """Back-to-back appointments should not conflict."""
        token = await login_as(client)
        service_id = await seed_service_and_schedule(duration_minutes=30)
        # Book 09:00-09:30
        resp1 = await create_appointment(client, token, service_id, start_at=MONDAY_9AM)
        assert resp1.status_code == 201
        # Book 09:30-10:00 -> adjacent, no overlap
        resp2 = await create_appointment(client, token, service_id, start_at=MONDAY_930)
        assert resp2.status_code == 201

    @pytest.mark.asyncio
    async def test_create_appointment_with_notes(self, client: AsyncClient):
        token = await login_as(client)
        service_id = await seed_service_and_schedule()
        resp = await create_appointment(
            client, token, service_id, notes="VIP customer"
        )
        assert resp.status_code == 201
        assert resp.json()["notes"] == "VIP customer"

    @pytest.mark.asyncio
    async def test_create_appointment_unauthenticated_returns_401(
        self, client: AsyncClient
    ):
        resp = await client.post(
            f"/api/v1/business/{TEST_BUSINESS_ID}/appointments",
            json={"service_id": str(uuid.uuid4()), "start_at": MONDAY_9AM},
        )
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_create_appointment_wrong_business_returns_403(
        self, client: AsyncClient
    ):
        token = await login_as(client)  # logged in as TEST_BUSINESS
        service_id = await seed_service_and_schedule()
        resp = await client.post(
            f"/api/v1/business/{OTHER_BUSINESS_ID}/appointments",
            json={"service_id": str(service_id), "start_at": MONDAY_9AM},
            headers=auth_header(token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /api/v1/appointments/{appointment_id}/cancel
# ---------------------------------------------------------------------------


class TestCancelAppointment:
    """Verify appointment cancellation endpoint."""

    @pytest.mark.asyncio
    async def test_cancel_appointment(self, client: AsyncClient):
        token = await login_as(client)
        service_id = await seed_service_and_schedule()
        resp = await create_appointment(client, token, service_id)
        appt_id = resp.json()["id"]

        cancel_resp = await client.patch(
            f"/api/v1/appointments/{appt_id}/cancel",
            headers=auth_header(token),
        )
        assert cancel_resp.status_code == 200
        data = cancel_resp.json()
        assert data["status"] == "cancelled"
        assert data["cancelled_at"] is not None

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_returns_404(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.patch(
            f"/api/v1/appointments/{uuid.uuid4()}/cancel",
            headers=auth_header(token),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_cancel_other_business_returns_403(self, client: AsyncClient):
        """Business B cannot cancel business A's appointment."""
        token_a = await login_as(client)
        service_id = await seed_service_and_schedule()
        resp = await create_appointment(client, token_a, service_id)
        appt_id = resp.json()["id"]

        token_b = await login_as(client, OTHER_EMAIL, OTHER_PASSWORD)
        cancel_resp = await client.patch(
            f"/api/v1/appointments/{appt_id}/cancel",
            headers=auth_header(token_b),
        )
        assert cancel_resp.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /api/v1/appointments/{appointment_id}/complete
# ---------------------------------------------------------------------------


class TestCompleteAppointment:
    """Verify appointment completion endpoint."""

    @pytest.mark.asyncio
    async def test_complete_appointment(self, client: AsyncClient):
        token = await login_as(client)
        service_id = await seed_service_and_schedule()
        resp = await create_appointment(client, token, service_id)
        appt_id = resp.json()["id"]

        complete_resp = await client.patch(
            f"/api/v1/appointments/{appt_id}/complete",
            headers=auth_header(token),
        )
        assert complete_resp.status_code == 200
        assert complete_resp.json()["status"] == "completed"

    @pytest.mark.asyncio
    async def test_complete_nonexistent_returns_404(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.patch(
            f"/api/v1/appointments/{uuid.uuid4()}/complete",
            headers=auth_header(token),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_complete_other_business_returns_403(self, client: AsyncClient):
        token_a = await login_as(client)
        service_id = await seed_service_and_schedule()
        resp = await create_appointment(client, token_a, service_id)
        appt_id = resp.json()["id"]

        token_b = await login_as(client, OTHER_EMAIL, OTHER_PASSWORD)
        complete_resp = await client.patch(
            f"/api/v1/appointments/{appt_id}/complete",
            headers=auth_header(token_b),
        )
        assert complete_resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/business/{business_id}/appointments?date=YYYY-MM-DD
# ---------------------------------------------------------------------------


class TestListAppointments:
    """Verify appointment listing endpoint."""

    @pytest.mark.asyncio
    async def test_list_appointments_empty(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/appointments?date={MONDAY_STR}",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_list_appointments_returns_all_statuses(self, client: AsyncClient):
        """GET should return confirmed, cancelled, and completed."""
        token = await login_as(client)
        service_id = await seed_service_and_schedule()

        # Create 3 appointments at different times
        r1 = await create_appointment(
            client, token, service_id, start_at=MONDAY_9AM
        )
        r2 = await create_appointment(
            client, token, service_id, start_at="2025-01-06T10:00:00Z"
        )
        r3 = await create_appointment(
            client, token, service_id, start_at="2025-01-06T11:00:00Z"
        )

        # Cancel one
        await client.patch(
            f"/api/v1/appointments/{r2.json()['id']}/cancel",
            headers=auth_header(token),
        )
        # Complete one
        await client.patch(
            f"/api/v1/appointments/{r3.json()['id']}/complete",
            headers=auth_header(token),
        )

        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/appointments?date={MONDAY_STR}",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3
        statuses = {d["status"] for d in data}
        assert statuses == {"confirmed", "cancelled", "completed"}

    @pytest.mark.asyncio
    async def test_list_appointments_wrong_business_returns_403(
        self, client: AsyncClient
    ):
        token = await login_as(client)  # TEST_BUSINESS
        resp = await client.get(
            f"/api/v1/business/{OTHER_BUSINESS_ID}/appointments?date={MONDAY_STR}",
            headers=auth_header(token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/business/{business_id}/availability
# ---------------------------------------------------------------------------


class TestAvailabilityEndpoint:
    """Verify availability GET endpoint."""

    @pytest.mark.asyncio
    async def test_availability_returns_slots(self, client: AsyncClient):
        token = await login_as(client)
        service_id = await seed_service_and_schedule(duration_minutes=30)

        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/availability"
            f"?date={MONDAY_STR}&service_id={service_id}",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) > 0
        assert data[0]["start"] == "09:00"
        assert data[0]["end"] == "09:30"

    @pytest.mark.asyncio
    async def test_availability_after_booking_removes_slot(self, client: AsyncClient):
        """Book 09:00-09:30, then 09:00 should no longer be available."""
        token = await login_as(client)
        service_id = await seed_service_and_schedule(duration_minutes=30)

        # Book 09:00
        book_resp = await create_appointment(
            client, token, service_id, start_at=MONDAY_9AM
        )
        assert book_resp.status_code == 201

        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/availability"
            f"?date={MONDAY_STR}&service_id={service_id}",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        starts = [slot["start"] for slot in resp.json()]
        assert "09:00" not in starts

    @pytest.mark.asyncio
    async def test_availability_unauthenticated_returns_401(self, client: AsyncClient):
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/availability"
            f"?date={MONDAY_STR}&service_id={uuid.uuid4()}",
        )
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_availability_wrong_business_returns_403(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/business/{OTHER_BUSINESS_ID}/availability"
            f"?date={MONDAY_STR}&service_id={uuid.uuid4()}",
            headers=auth_header(token),
        )
        assert resp.status_code == 403

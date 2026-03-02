"""
TDD tests for TASK-4: Schedules CRUD endpoints.

RED phase -- these tests describe the desired behavior.
All should fail until the endpoints are implemented.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import (
    OTHER_BUSINESS_ID,
    OTHER_EMAIL,
    OTHER_PASSWORD,
    TEST_BUSINESS_ID,
    auth_header,
    login_as,
)


# ---------------------------------------------------------------------------
# GET /api/v1/business/{business_id}/schedules
# ---------------------------------------------------------------------------


class TestGetSchedules:
    """Verify schedule listing endpoint."""

    @pytest.mark.asyncio
    async def test_get_empty_schedules(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_get_schedules_after_put(self, client: AsyncClient):
        token = await login_as(client)
        slots = [
            {"day_of_week": 0, "start_time": "09:00", "end_time": "17:00"},
            {"day_of_week": 1, "start_time": "10:00", "end_time": "18:00"},
        ]
        await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": slots},
            headers=auth_header(token),
        )

        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        days = sorted([s["day_of_week"] for s in data])
        assert days == [0, 1]

    @pytest.mark.asyncio
    async def test_get_schedules_wrong_business_returns_403(self, client: AsyncClient):
        token = await login_as(client)  # TEST_BUSINESS
        resp = await client.get(
            f"/api/v1/business/{OTHER_BUSINESS_ID}/schedules",
            headers=auth_header(token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# PUT /api/v1/business/{business_id}/schedules
# ---------------------------------------------------------------------------


class TestPutSchedules:
    """Verify schedule replacement endpoint."""

    @pytest.mark.asyncio
    async def test_put_schedule_valid_slots(self, client: AsyncClient):
        token = await login_as(client)
        slots = [
            {"day_of_week": 0, "start_time": "09:00", "end_time": "17:00"},
            {"day_of_week": 2, "start_time": "08:00", "end_time": "12:00"},
            {"day_of_week": 4, "start_time": "14:00", "end_time": "20:00"},
        ]
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": slots},
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3

    @pytest.mark.asyncio
    async def test_put_schedule_replaces_previous(self, client: AsyncClient):
        """PUT is idempotent: replaces entire schedule, not appends."""
        token = await login_as(client)

        # First PUT: 3 slots
        await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": 0, "start_time": "09:00", "end_time": "17:00"},
                {"day_of_week": 1, "start_time": "09:00", "end_time": "17:00"},
                {"day_of_week": 2, "start_time": "09:00", "end_time": "17:00"},
            ]},
            headers=auth_header(token),
        )

        # Second PUT: 1 slot (should replace, not append)
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": 5, "start_time": "10:00", "end_time": "14:00"},
            ]},
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["day_of_week"] == 5

        # Verify via GET
        get_resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            headers=auth_header(token),
        )
        assert len(get_resp.json()) == 1

    @pytest.mark.asyncio
    async def test_put_schedule_empty_clears_all(self, client: AsyncClient):
        """Sending empty slots should remove all schedule entries."""
        token = await login_as(client)

        # Create some slots
        await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": 0, "start_time": "09:00", "end_time": "17:00"},
            ]},
            headers=auth_header(token),
        )

        # Clear with empty
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": []},
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_put_schedule_invalid_day_returns_422(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": 7, "start_time": "09:00", "end_time": "17:00"},
            ]},
            headers=auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_put_schedule_negative_day_returns_422(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": -1, "start_time": "09:00", "end_time": "17:00"},
            ]},
            headers=auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_put_schedule_end_before_start_returns_422(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": 0, "start_time": "17:00", "end_time": "09:00"},
            ]},
            headers=auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_put_schedule_equal_times_returns_422(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": 0, "start_time": "09:00", "end_time": "09:00"},
            ]},
            headers=auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_put_schedule_wrong_business_returns_403(self, client: AsyncClient):
        token = await login_as(client)  # TEST_BUSINESS
        resp = await client.put(
            f"/api/v1/business/{OTHER_BUSINESS_ID}/schedules",
            json={"slots": [
                {"day_of_week": 0, "start_time": "09:00", "end_time": "17:00"},
            ]},
            headers=auth_header(token),
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_put_schedule_unauthenticated_returns_401(self, client: AsyncClient):
        resp = await client.put(
            f"/api/v1/business/{TEST_BUSINESS_ID}/schedules",
            json={"slots": []},
        )
        assert resp.status_code == 401

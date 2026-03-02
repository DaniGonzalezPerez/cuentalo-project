"""
TDD tests for TASK-4: Services CRUD endpoints.

RED phase -- these tests describe the desired behavior.
All should fail until the endpoints are implemented.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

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


async def create_service(
    client: AsyncClient,
    token: str,
    business_id: uuid.UUID | None = None,
    *,
    name: str = "Haircut",
    duration_minutes: int = 30,
    price: float | None = 15.00,
) -> dict:
    """Helper to create a service and return the response JSON."""
    bid = business_id or TEST_BUSINESS_ID
    resp = await client.post(
        f"/api/v1/business/{bid}/services",
        json={"name": name, "duration_minutes": duration_minutes, "price": price},
        headers=auth_header(token),
    )
    return resp


# ---------------------------------------------------------------------------
# POST /api/v1/business/{business_id}/services
# ---------------------------------------------------------------------------


class TestCreateService:
    """Verify service creation endpoint."""

    @pytest.mark.asyncio
    async def test_create_service_returns_201(self, client: AsyncClient):
        token = await login_as(client)
        resp = await create_service(client, token)
        assert resp.status_code == 201
        data = resp.json()
        assert "id" in data
        assert data["name"] == "Haircut"
        assert data["duration_minutes"] == 30
        assert data["price"] == 15.00
        assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_create_service_missing_name_returns_422(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.post(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services",
            json={"duration_minutes": 30},
            headers=auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_service_zero_duration_returns_422(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.post(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services",
            json={"name": "Bad", "duration_minutes": 0},
            headers=auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_service_negative_duration_returns_422(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.post(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services",
            json={"name": "Bad", "duration_minutes": -5},
            headers=auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_service_without_price(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.post(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services",
            json={"name": "Free Service", "duration_minutes": 15},
            headers=auth_header(token),
        )
        assert resp.status_code == 201
        assert resp.json()["price"] is None

    @pytest.mark.asyncio
    async def test_create_service_unauthenticated_returns_401(self, client: AsyncClient):
        resp = await client.post(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services",
            json={"name": "Haircut", "duration_minutes": 30},
        )
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_create_service_wrong_business_returns_403(self, client: AsyncClient):
        """Business A cannot create services for business B."""
        token = await login_as(client)  # logged in as TEST_BUSINESS
        resp = await create_service(
            client, token, business_id=OTHER_BUSINESS_ID, name="Sneaky"
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/business/{business_id}/services
# ---------------------------------------------------------------------------


class TestListServices:
    """Verify service listing endpoint."""

    @pytest.mark.asyncio
    async def test_list_services_empty(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_list_services_returns_active_only(self, client: AsyncClient):
        token = await login_as(client)
        # Create two services
        await create_service(client, token, name="Active1", duration_minutes=30)
        svc2 = await create_service(client, token, name="ToDeactivate", duration_minutes=45)
        svc2_id = svc2.json()["id"]

        # Soft-delete the second one
        await client.delete(
            f"/api/v1/services/{svc2_id}",
            headers=auth_header(token),
        )

        # List should return only active
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Active1"

    @pytest.mark.asyncio
    async def test_list_services_include_inactive(self, client: AsyncClient):
        token = await login_as(client)
        await create_service(client, token, name="Active", duration_minutes=30)
        svc2 = await create_service(client, token, name="Inactive", duration_minutes=45)
        svc2_id = svc2.json()["id"]

        # Soft-delete
        await client.delete(
            f"/api/v1/services/{svc2_id}",
            headers=auth_header(token),
        )

        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services?include_inactive=true",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    @pytest.mark.asyncio
    async def test_list_services_wrong_business_returns_403(self, client: AsyncClient):
        token = await login_as(client)  # TEST_BUSINESS
        resp = await client.get(
            f"/api/v1/business/{OTHER_BUSINESS_ID}/services",
            headers=auth_header(token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /api/v1/services/{service_id}
# ---------------------------------------------------------------------------


class TestUpdateService:
    """Verify service update endpoint."""

    @pytest.mark.asyncio
    async def test_update_service_name(self, client: AsyncClient):
        token = await login_as(client)
        resp = await create_service(client, token, name="OldName")
        svc_id = resp.json()["id"]

        patch_resp = await client.patch(
            f"/api/v1/services/{svc_id}",
            json={"name": "NewName"},
            headers=auth_header(token),
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["name"] == "NewName"

    @pytest.mark.asyncio
    async def test_update_service_duration(self, client: AsyncClient):
        token = await login_as(client)
        resp = await create_service(client, token)
        svc_id = resp.json()["id"]

        patch_resp = await client.patch(
            f"/api/v1/services/{svc_id}",
            json={"duration_minutes": 60},
            headers=auth_header(token),
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["duration_minutes"] == 60

    @pytest.mark.asyncio
    async def test_update_service_not_found_returns_404(self, client: AsyncClient):
        token = await login_as(client)
        fake_id = uuid.uuid4()
        resp = await client.patch(
            f"/api/v1/services/{fake_id}",
            json={"name": "Ghost"},
            headers=auth_header(token),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_update_service_wrong_owner_returns_403(self, client: AsyncClient):
        """Business B cannot update business A's service."""
        token_a = await login_as(client)
        resp = await create_service(client, token_a, name="Owned by A")
        svc_id = resp.json()["id"]

        token_b = await login_as(client, OTHER_EMAIL, OTHER_PASSWORD)
        patch_resp = await client.patch(
            f"/api/v1/services/{svc_id}",
            json={"name": "Hijacked"},
            headers=auth_header(token_b),
        )
        assert patch_resp.status_code == 403


# ---------------------------------------------------------------------------
# DELETE /api/v1/services/{service_id}  (soft delete)
# ---------------------------------------------------------------------------


class TestDeleteService:
    """Verify service soft-delete endpoint."""

    @pytest.mark.asyncio
    async def test_delete_service_returns_204(self, client: AsyncClient):
        token = await login_as(client)
        resp = await create_service(client, token)
        svc_id = resp.json()["id"]

        del_resp = await client.delete(
            f"/api/v1/services/{svc_id}",
            headers=auth_header(token),
        )
        assert del_resp.status_code == 204

    @pytest.mark.asyncio
    async def test_delete_service_sets_inactive(self, client: AsyncClient):
        """Soft delete should set is_active=False, not remove the row."""
        token = await login_as(client)
        resp = await create_service(client, token, name="WillBeDeleted")
        svc_id = resp.json()["id"]

        await client.delete(
            f"/api/v1/services/{svc_id}",
            headers=auth_header(token),
        )

        # Verify row still exists via include_inactive
        list_resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/services?include_inactive=true",
            headers=auth_header(token),
        )
        services = list_resp.json()
        deleted = [s for s in services if s["id"] == svc_id]
        assert len(deleted) == 1
        assert deleted[0]["is_active"] is False

    @pytest.mark.asyncio
    async def test_delete_service_not_found_returns_404(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.delete(
            f"/api/v1/services/{uuid.uuid4()}",
            headers=auth_header(token),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_service_wrong_owner_returns_403(self, client: AsyncClient):
        token_a = await login_as(client)
        resp = await create_service(client, token_a)
        svc_id = resp.json()["id"]

        token_b = await login_as(client, OTHER_EMAIL, OTHER_PASSWORD)
        del_resp = await client.delete(
            f"/api/v1/services/{svc_id}",
            headers=auth_header(token_b),
        )
        assert del_resp.status_code == 403

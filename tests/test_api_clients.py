"""
TDD tests for TASK-4: Clients CRUD endpoints.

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
from backend.app.models.client import Client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def seed_clients(business_id: uuid.UUID, count: int = 3) -> list[uuid.UUID]:
    """Seed N clients for a business, return their IDs."""
    ids = []
    async with test_session_factory() as session:
        for i in range(count):
            c = Client(
                id=uuid.uuid4(),
                business_id=business_id,
                name=f"Client {i + 1}",
                phone=f"+1234567890{i}",
            )
            session.add(c)
            ids.append(c.id)
        await session.commit()
    return ids


# ---------------------------------------------------------------------------
# GET /api/v1/business/{business_id}/clients
# ---------------------------------------------------------------------------


class TestListClients:
    """Verify client listing endpoint with pagination."""

    @pytest.mark.asyncio
    async def test_list_clients_empty(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/clients",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0
        assert data["page"] == 1
        assert data["size"] == 20

    @pytest.mark.asyncio
    async def test_list_clients_with_data(self, client: AsyncClient):
        await seed_clients(TEST_BUSINESS_ID, count=3)
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/clients",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["items"]) == 3

    @pytest.mark.asyncio
    async def test_list_clients_pagination(self, client: AsyncClient):
        await seed_clients(TEST_BUSINESS_ID, count=3)
        token = await login_as(client)

        # Page 1 with size 2
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/clients?page=1&size=2",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) == 2
        assert data["total"] == 3
        assert data["page"] == 1
        assert data["size"] == 2

        # Page 2 with size 2
        resp2 = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/clients?page=2&size=2",
            headers=auth_header(token),
        )
        data2 = resp2.json()
        assert len(data2["items"]) == 1
        assert data2["page"] == 2

    @pytest.mark.asyncio
    async def test_list_clients_wrong_business_returns_403(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/business/{OTHER_BUSINESS_ID}/clients",
            headers=auth_header(token),
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_list_clients_unauthenticated_returns_401(self, client: AsyncClient):
        resp = await client.get(
            f"/api/v1/business/{TEST_BUSINESS_ID}/clients",
        )
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GET /api/v1/clients/{client_id}
# ---------------------------------------------------------------------------


class TestGetClient:
    """Verify single client retrieval."""

    @pytest.mark.asyncio
    async def test_get_client_success(self, client: AsyncClient):
        ids = await seed_clients(TEST_BUSINESS_ID, count=1)
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/clients/{ids[0]}",
            headers=auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == str(ids[0])
        assert data["name"] == "Client 1"

    @pytest.mark.asyncio
    async def test_get_client_not_found_returns_404(self, client: AsyncClient):
        token = await login_as(client)
        resp = await client.get(
            f"/api/v1/clients/{uuid.uuid4()}",
            headers=auth_header(token),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_get_client_wrong_owner_returns_403(self, client: AsyncClient):
        """Business B cannot view business A's client."""
        ids = await seed_clients(TEST_BUSINESS_ID, count=1)
        token_b = await login_as(client, OTHER_EMAIL, OTHER_PASSWORD)
        resp = await client.get(
            f"/api/v1/clients/{ids[0]}",
            headers=auth_header(token_b),
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_get_client_unauthenticated_returns_401(self, client: AsyncClient):
        ids = await seed_clients(TEST_BUSINESS_ID, count=1)
        resp = await client.get(
            f"/api/v1/clients/{ids[0]}",
        )
        assert resp.status_code == 401

"""
TDD tests for TASK-3: Auth API endpoints.

Tests for:
- POST /api/v1/auth/login
- POST /api/v1/auth/refresh
- GET /health
- GET /api/v1/health

Uses shared conftest infrastructure (async SQLite in-memory database).
"""
from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from backend.app.core.security import hash_password
from backend.app.models.business import Business
from tests.conftest import TEST_BUSINESS_ID, TEST_EMAIL, TEST_PASSWORD, test_session_factory


# ---------------------------------------------------------------------------
# Health endpoints
# ---------------------------------------------------------------------------


class TestHealthEndpoints:
    """Verify health check endpoints."""

    @pytest.mark.asyncio
    async def test_root_health(self, client: AsyncClient):
        resp = await client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"

    @pytest.mark.asyncio
    async def test_api_health(self, client: AsyncClient):
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"


# ---------------------------------------------------------------------------
# POST /api/v1/auth/login
# ---------------------------------------------------------------------------


class TestLoginEndpoint:
    """Verify login endpoint behavior."""

    @pytest.mark.asyncio
    async def test_login_valid_credentials(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": TEST_EMAIL, "password": "wrongpassword"},
        )
        assert resp.status_code == 401
        assert "detail" in resp.json()

    @pytest.mark.asyncio
    async def test_login_nonexistent_email(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "irrelevant"},
        )
        assert resp.status_code == 401
        assert "detail" in resp.json()

    @pytest.mark.asyncio
    async def test_login_inactive_business(self, client: AsyncClient):
        """Inactive business should be rejected."""
        async with test_session_factory() as session:
            biz = Business(
                id=uuid.uuid4(),
                name="Inactive Biz",
                owner_name="Inactive Owner",
                email="inactive@cuadralo.com",
                password_hash=hash_password("pass123"),
                is_active=False,
            )
            session.add(biz)
            await session.commit()

        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "inactive@cuadralo.com", "password": "pass123"},
        )
        assert resp.status_code == 403
        assert "detail" in resp.json()

    @pytest.mark.asyncio
    async def test_login_missing_fields(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": TEST_EMAIL},
        )
        assert resp.status_code == 422  # Validation error

    @pytest.mark.asyncio
    async def test_login_token_contains_business_id(self, client: AsyncClient):
        """JWT sub claim should contain the business ID."""
        from backend.app.core.security import decode_token

        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
        )
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        payload = decode_token(token)
        assert payload["sub"] == str(TEST_BUSINESS_ID)


# ---------------------------------------------------------------------------
# POST /api/v1/auth/refresh
# ---------------------------------------------------------------------------


class TestRefreshEndpoint:
    """Verify token refresh endpoint behavior."""

    @pytest.mark.asyncio
    async def test_refresh_valid_token(self, client: AsyncClient):
        # First, login to get a refresh token
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
        )
        refresh_token = login_resp.json()["refresh_token"]

        # Use the refresh token to get a new access token
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_refresh_invalid_token(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid.jwt.token"},
        )
        assert resp.status_code == 401
        assert "detail" in resp.json()

    @pytest.mark.asyncio
    async def test_refresh_missing_token(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={},
        )
        assert resp.status_code == 422

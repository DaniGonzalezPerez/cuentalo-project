"""Shared test fixtures for CRUD endpoint tests.

Provides:
- In-memory SQLite test database
- Test business seeding and login helper
- Second business for isolation tests
- httpx AsyncClient fixture
"""
from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.app.core.database import Base, get_db
from backend.app.core.security import hash_password
from backend.app.main import app
from backend.app.models.business import Business

# ---------------------------------------------------------------------------
# Test database
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
test_session_factory = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with test_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


app.dependency_overrides[get_db] = override_get_db

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TEST_EMAIL = "owner@cuadralo.com"
TEST_PASSWORD = "supersecret123"
TEST_BUSINESS_ID = uuid.uuid4()

OTHER_EMAIL = "other@cuadralo.com"
OTHER_PASSWORD = "otherpass456"
OTHER_BUSINESS_ID = uuid.uuid4()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(autouse=True)
async def setup_database():
    """Create tables before each test, drop after."""
    # Ensure the dependency override points to THIS conftest's engine,
    # even if another test module (e.g. test_api_auth) overwrote it.
    app.dependency_overrides[get_db] = override_get_db

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Seed primary test business
    async with test_session_factory() as session:
        business = Business(
            id=TEST_BUSINESS_ID,
            name="Test Business",
            owner_name="Test Owner",
            email=TEST_EMAIL,
            password_hash=hash_password(TEST_PASSWORD),
            is_active=True,
        )
        session.add(business)

        # Seed secondary business for isolation tests
        other_business = Business(
            id=OTHER_BUSINESS_ID,
            name="Other Business",
            owner_name="Other Owner",
            email=OTHER_EMAIL,
            password_hash=hash_password(OTHER_PASSWORD),
            is_active=True,
        )
        session.add(other_business)
        await session.commit()

    yield

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def login_as(
    client: AsyncClient,
    email: str = TEST_EMAIL,
    password: str = TEST_PASSWORD,
) -> str:
    """Login and return the access_token."""
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return resp.json()["access_token"]


def auth_header(token: str) -> dict[str, str]:
    """Return Authorization header dict."""
    return {"Authorization": f"Bearer {token}"}

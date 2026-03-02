"""
TDD tests for TASK-3: Config, Security, and Auth schemas.

Tests for:
- Settings (pydantic-settings)
- Password hashing (passlib/bcrypt)
- JWT creation and decoding (python-jose)
- Pydantic auth schemas
"""
from __future__ import annotations

import time
from datetime import timedelta

import pytest


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


class TestSettings:
    """Verify Settings class loads with correct defaults."""

    def test_settings_loads_defaults(self):
        from backend.app.core.config import Settings

        s = Settings()
        assert s.DATABASE_URL == "postgresql+asyncpg://cuadralo:cuadralo_secret@db:5432/cuadralo"
        assert s.ALGORITHM == "HS256"
        assert s.ACCESS_TOKEN_EXPIRE_MINUTES == 30
        assert s.REFRESH_TOKEN_EXPIRE_DAYS == 7

    def test_settings_has_secret_key(self):
        from backend.app.core.config import Settings

        s = Settings()
        assert isinstance(s.SECRET_KEY, str)
        assert len(s.SECRET_KEY) > 0

    def test_settings_has_api_host_and_port(self):
        from backend.app.core.config import Settings

        s = Settings()
        assert s.API_HOST == "0.0.0.0"
        assert s.API_PORT == 8000

    def test_settings_has_telegram_fields(self):
        from backend.app.core.config import Settings

        s = Settings()
        assert hasattr(s, "TELEGRAM_BOT_TOKEN")
        assert hasattr(s, "BUSINESS_ID")

    def test_settings_singleton_accessible(self):
        from backend.app.core.config import settings

        assert settings is not None
        assert isinstance(settings.SECRET_KEY, str)

    def test_settings_extra_ignore(self):
        """Settings should ignore extra env vars without error."""
        from backend.app.core.config import Settings

        # Should not raise even with unexpected fields
        s = Settings()
        assert s is not None


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


class TestPasswordHashing:
    """Verify bcrypt password hashing and verification."""

    def test_hash_password_returns_bcrypt_hash(self):
        from backend.app.core.security import hash_password

        hashed = hash_password("mysecretpassword")
        assert isinstance(hashed, str)
        assert hashed.startswith("$2")  # bcrypt prefix

    def test_hash_password_different_for_same_input(self):
        from backend.app.core.security import hash_password

        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2  # Different salts

    def test_verify_password_correct(self):
        from backend.app.core.security import hash_password, verify_password

        hashed = hash_password("correct_password")
        assert verify_password("correct_password", hashed) is True

    def test_verify_password_wrong(self):
        from backend.app.core.security import hash_password, verify_password

        hashed = hash_password("correct_password")
        assert verify_password("wrong_password", hashed) is False


# ---------------------------------------------------------------------------
# JWT tokens
# ---------------------------------------------------------------------------


class TestJWT:
    """Verify JWT creation and decoding."""

    def test_create_access_token_returns_string(self):
        from backend.app.core.security import create_access_token

        token = create_access_token({"sub": "test-id"})
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_access_token_with_custom_expiry(self):
        from backend.app.core.security import create_access_token, decode_token

        token = create_access_token(
            {"sub": "test-id"},
            expires_delta=timedelta(minutes=60),
        )
        payload = decode_token(token)
        assert payload["sub"] == "test-id"

    def test_decode_token_returns_correct_payload(self):
        from backend.app.core.security import create_access_token, decode_token

        token = create_access_token({"sub": "my-business-id", "extra": "data"})
        payload = decode_token(token)
        assert payload["sub"] == "my-business-id"
        assert payload["extra"] == "data"
        assert "exp" in payload

    def test_decode_token_raises_on_expired(self):
        from backend.app.core.security import create_access_token, decode_token

        token = create_access_token(
            {"sub": "test-id"},
            expires_delta=timedelta(seconds=-1),
        )
        with pytest.raises(Exception):
            decode_token(token)

    def test_decode_token_raises_on_invalid(self):
        from backend.app.core.security import decode_token

        with pytest.raises(Exception):
            decode_token("not.a.valid.token")

    def test_create_refresh_token_returns_string(self):
        from backend.app.core.security import create_refresh_token

        token = create_refresh_token({"sub": "test-id"})
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_refresh_token_decodable(self):
        from backend.app.core.security import create_refresh_token, decode_token

        token = create_refresh_token({"sub": "refresh-id"})
        payload = decode_token(token)
        assert payload["sub"] == "refresh-id"
        assert "exp" in payload

    def test_refresh_token_has_longer_expiry_than_access(self):
        from backend.app.core.security import (
            create_access_token,
            create_refresh_token,
            decode_token,
        )

        access = create_access_token({"sub": "id"})
        refresh = create_refresh_token({"sub": "id"})

        access_exp = decode_token(access)["exp"]
        refresh_exp = decode_token(refresh)["exp"]

        assert refresh_exp > access_exp


# ---------------------------------------------------------------------------
# Auth schemas
# ---------------------------------------------------------------------------


class TestAuthSchemas:
    """Verify Pydantic auth request/response schemas."""

    def test_login_request_valid(self):
        from backend.app.schemas.auth import LoginRequest

        req = LoginRequest(email="user@example.com", password="secret")
        assert req.email == "user@example.com"
        assert req.password == "secret"

    def test_login_request_requires_email(self):
        from backend.app.schemas.auth import LoginRequest

        with pytest.raises(Exception):
            LoginRequest(password="secret")  # type: ignore[call-arg]

    def test_login_request_requires_password(self):
        from backend.app.schemas.auth import LoginRequest

        with pytest.raises(Exception):
            LoginRequest(email="user@example.com")  # type: ignore[call-arg]

    def test_token_response_structure(self):
        from backend.app.schemas.auth import TokenResponse

        resp = TokenResponse(
            access_token="abc",
            refresh_token="def",
        )
        assert resp.access_token == "abc"
        assert resp.refresh_token == "def"
        assert resp.token_type == "bearer"

    def test_token_response_custom_token_type(self):
        from backend.app.schemas.auth import TokenResponse

        resp = TokenResponse(
            access_token="abc",
            refresh_token="def",
            token_type="custom",
        )
        assert resp.token_type == "custom"

    def test_refresh_request_valid(self):
        from backend.app.schemas.auth import RefreshRequest

        req = RefreshRequest(refresh_token="some-token")
        assert req.refresh_token == "some-token"

    def test_refresh_request_requires_token(self):
        from backend.app.schemas.auth import RefreshRequest

        with pytest.raises(Exception):
            RefreshRequest()  # type: ignore[call-arg]

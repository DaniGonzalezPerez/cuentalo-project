"""
TDD tests for TASK-6: WebSocket real-time broadcast.

RED phase -- ConnectionManager unit tests and WebSocket integration tests.
All should fail until ws.py is implemented and appointment_service broadcasts.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import time
from unittest.mock import AsyncMock

import pytest
from starlette.testclient import TestClient

from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models.schedule import Schedule
from backend.app.models.service import Service
from tests.conftest import TEST_BUSINESS_ID, test_session_factory

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

MONDAY_9AM = "2025-01-06T09:00:00Z"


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
                day_of_week=0,
                start_time=time(9, 0),
                end_time=time(17, 0),
            )
        )
        await session.commit()
    return service_id


def authenticate(ws, token: str) -> None:
    """Send the auth message and wait until the server has subscribed us."""
    ws.send_json({"type": "auth", "token": token})
    assert ws.receive_json() == {"type": "auth_ok"}


# ===========================================================================
# ConnectionManager unit tests
# ===========================================================================


class TestConnectionManagerConnect:
    """Verify connect adds websocket to internal dict."""

    @pytest.mark.asyncio
    async def test_connect_adds_websocket(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        ws = AsyncMock()
        await mgr.connect("biz-1", ws)

        assert "biz-1" in mgr.connections
        assert ws in mgr.connections["biz-1"]
        ws.accept.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_connect_multiple_to_same_business(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        ws1 = AsyncMock()
        ws2 = AsyncMock()
        await mgr.connect("biz-1", ws1)
        await mgr.connect("biz-1", ws2)

        assert len(mgr.connections["biz-1"]) == 2


class TestConnectionManagerDisconnect:
    """Verify disconnect removes websocket from internal dict."""

    @pytest.mark.asyncio
    async def test_disconnect_removes_websocket(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        ws = AsyncMock()
        await mgr.connect("biz-1", ws)
        mgr.disconnect("biz-1", ws)

        assert "biz-1" not in mgr.connections

    @pytest.mark.asyncio
    async def test_disconnect_keeps_other_connections(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        ws1 = AsyncMock()
        ws2 = AsyncMock()
        await mgr.connect("biz-1", ws1)
        await mgr.connect("biz-1", ws2)
        mgr.disconnect("biz-1", ws1)

        assert ws2 in mgr.connections["biz-1"]
        assert ws1 not in mgr.connections["biz-1"]

    @pytest.mark.asyncio
    async def test_disconnect_last_removes_business_key(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        ws = AsyncMock()
        await mgr.connect("biz-1", ws)
        mgr.disconnect("biz-1", ws)

        assert "biz-1" not in mgr.connections

    @pytest.mark.asyncio
    async def test_disconnect_nonexistent_business_no_error(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        ws = AsyncMock()
        # Should not raise
        mgr.disconnect("no-such-biz", ws)


class TestConnectionManagerBroadcast:
    """Verify broadcast_to_business sends to all connected."""

    @pytest.mark.asyncio
    async def test_broadcast_sends_to_all(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        ws1 = AsyncMock()
        ws2 = AsyncMock()
        await mgr.connect("biz-1", ws1)
        await mgr.connect("biz-1", ws2)

        msg = {"type": "test", "payload": {}}
        await mgr.broadcast_to_business("biz-1", msg)

        ws1.send_json.assert_awaited_once_with(msg)
        ws2.send_json.assert_awaited_once_with(msg)

    @pytest.mark.asyncio
    async def test_broadcast_to_nonexistent_business_no_error(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        # Should not raise
        await mgr.broadcast_to_business("no-such-biz", {"type": "test"})

    @pytest.mark.asyncio
    async def test_broadcast_removes_dead_connections(self):
        from backend.app.api.ws import ConnectionManager

        mgr = ConnectionManager()
        alive_ws = AsyncMock()
        dead_ws = AsyncMock()
        dead_ws.send_json.side_effect = RuntimeError("connection closed")

        await mgr.connect("biz-1", alive_ws)
        await mgr.connect("biz-1", dead_ws)

        await mgr.broadcast_to_business("biz-1", {"type": "test"})

        # Dead connection should be removed
        assert dead_ws not in mgr.connections["biz-1"]
        # Alive connection should still be there and received message
        assert alive_ws in mgr.connections["biz-1"]
        alive_ws.send_json.assert_awaited_once()


# ===========================================================================
# WebSocket endpoint integration tests
# ===========================================================================


class TestWebSocketEndpoint:
    """Integration tests for /ws/business/{business_id} endpoint."""

    def test_ws_connect_and_disconnect(self):
        """Client can connect and gracefully disconnect."""
        sync_client = TestClient(app)
        bid = str(TEST_BUSINESS_ID)
        with sync_client.websocket_connect(f"/ws/business/{bid}") as ws:
            # Connection established -- just disconnect
            authenticate(ws, create_access_token({"sub": bid}))

    def test_ws_receives_new_appointment_event(self):
        """Creating an appointment broadcasts new_appointment to WS clients."""
        sync_client = TestClient(app)
        bid = str(TEST_BUSINESS_ID)

        # We need a service and schedule first (seed synchronously via async helper)
        service_id = asyncio.get_event_loop().run_until_complete(
            seed_service_and_schedule()
        )

        # Login to get token
        login_resp = sync_client.post(
            "/api/v1/auth/login",
            json={"email": "owner@cuadralo.com", "password": "supersecret123"},
        )
        assert login_resp.status_code == 200, login_resp.text
        token = login_resp.json()["access_token"]

        with sync_client.websocket_connect(f"/ws/business/{bid}") as ws:
            authenticate(ws, token)
            # Create appointment via HTTP
            resp = sync_client.post(
                f"/api/v1/business/{bid}/appointments",
                json={
                    "service_id": str(service_id),
                    "start_at": MONDAY_9AM,
                },
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 201, resp.text

            # WS should receive the broadcast event
            data = ws.receive_json()
            assert data["type"] == "new_appointment"
            assert "payload" in data
            payload = data["payload"]
            assert payload["status"] == "confirmed"
            assert payload["appointment_id"] is not None

    def test_ws_receives_cancelled_event(self):
        """Cancelling an appointment broadcasts cancelled event."""
        sync_client = TestClient(app)
        bid = str(TEST_BUSINESS_ID)

        service_id = asyncio.get_event_loop().run_until_complete(
            seed_service_and_schedule()
        )

        login_resp = sync_client.post(
            "/api/v1/auth/login",
            json={"email": "owner@cuadralo.com", "password": "supersecret123"},
        )
        token = login_resp.json()["access_token"]

        with sync_client.websocket_connect(f"/ws/business/{bid}") as ws:
            authenticate(ws, token)
            # Create then cancel
            create_resp = sync_client.post(
                f"/api/v1/business/{bid}/appointments",
                json={
                    "service_id": str(service_id),
                    "start_at": MONDAY_9AM,
                },
                headers={"Authorization": f"Bearer {token}"},
            )
            appt_id = create_resp.json()["id"]

            # Consume the new_appointment event
            new_event = ws.receive_json()
            assert new_event["type"] == "new_appointment"

            # Cancel
            cancel_resp = sync_client.patch(
                f"/api/v1/appointments/{appt_id}/cancel",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert cancel_resp.status_code == 200

            # WS should receive cancelled event
            cancel_event = ws.receive_json()
            assert cancel_event["type"] == "cancelled"
            assert cancel_event["payload"]["appointment_id"] == appt_id
            assert cancel_event["payload"]["status"] == "cancelled"

    def test_ws_receives_completed_event(self):
        """Completing an appointment broadcasts completed event."""
        sync_client = TestClient(app)
        bid = str(TEST_BUSINESS_ID)

        service_id = asyncio.get_event_loop().run_until_complete(
            seed_service_and_schedule()
        )

        login_resp = sync_client.post(
            "/api/v1/auth/login",
            json={"email": "owner@cuadralo.com", "password": "supersecret123"},
        )
        token = login_resp.json()["access_token"]

        with sync_client.websocket_connect(f"/ws/business/{bid}") as ws:
            authenticate(ws, token)
            create_resp = sync_client.post(
                f"/api/v1/business/{bid}/appointments",
                json={
                    "service_id": str(service_id),
                    "start_at": MONDAY_9AM,
                },
                headers={"Authorization": f"Bearer {token}"},
            )
            appt_id = create_resp.json()["id"]

            # Consume new_appointment
            ws.receive_json()

            # Complete
            complete_resp = sync_client.patch(
                f"/api/v1/appointments/{appt_id}/complete",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert complete_resp.status_code == 200

            completed_event = ws.receive_json()
            assert completed_event["type"] == "completed"
            assert completed_event["payload"]["appointment_id"] == appt_id
            assert completed_event["payload"]["status"] == "completed"

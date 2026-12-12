"""Regression tests: one tenant (or a stranger) must not reach another's data."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.app.api.ws import manager
from backend.app.core.config import settings
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.service import Service
from backend.app.services import export_service
from backend.app.services.appointment_service import create_appointment
from tests.conftest import (
    OTHER_BUSINESS_ID,
    TEST_BUSINESS_ID,
    auth_header,
    login_as,
    test_session_factory,
)

EXPORT_URL = "/api/v1/export/appointments"


async def seed_appointment(business_id: uuid.UUID, client_name: str) -> None:
    start = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
    async with test_session_factory() as session:
        client = Client(business_id=business_id, name=client_name, phone="600000000")
        session.add(client)
        await session.flush()
        session.add(
            Appointment(
                business_id=business_id,
                client_id=client.id,
                start_at=start,
                end_at=start + timedelta(minutes=30),
            )
        )
        await session.commit()


@pytest.mark.asyncio
class TestExportIsolation:
    async def test_export_requires_login(self, client):
        await seed_appointment(TEST_BUSINESS_ID, "Ana")

        resp = await client.get(EXPORT_URL)

        assert resp.status_code == 401

    async def test_json_export_only_has_own_business(self, client):
        await seed_appointment(TEST_BUSINESS_ID, "Ana")
        await seed_appointment(OTHER_BUSINESS_ID, "Berta")
        token = await login_as(client)

        resp = await client.get(EXPORT_URL, headers=auth_header(token))

        assert resp.status_code == 200
        assert [row["client_name"] for row in resp.json()] == ["Ana"]

    async def test_csv_export_only_has_own_business(self, client):
        await seed_appointment(TEST_BUSINESS_ID, "Ana")
        await seed_appointment(OTHER_BUSINESS_ID, "Berta")
        token = await login_as(client)

        resp = await client.get(f"{EXPORT_URL}?fmt=csv", headers=auth_header(token))

        assert resp.status_code == 200
        assert "attachment" in resp.headers["content-disposition"]
        assert "Ana" in resp.text
        assert "Berta" not in resp.text


@pytest.mark.asyncio
class TestBookingWritesNoDump:
    async def test_booking_leaves_no_export_file(self, tmp_path, monkeypatch):
        monkeypatch.setattr(export_service, "DATA_DIR", tmp_path, raising=False)
        service_id = uuid.uuid4()
        async with test_session_factory() as session:
            session.add(
                Service(
                    id=service_id,
                    business_id=TEST_BUSINESS_ID,
                    name="Corte",
                    duration_minutes=30,
                )
            )
            await session.commit()

            await create_appointment(
                session,
                business_id=TEST_BUSINESS_ID,
                service_id=service_id,
                start_at=datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc),
            )

        assert list(tmp_path.iterdir()) == []


@pytest.mark.asyncio
class TestBookingStaysInsideTenant:
    @pytest.mark.parametrize("foreign", ["service_id", "client_id"])
    async def test_cannot_book_with_another_business_record(self, client, foreign):
        ids = {}
        async with test_session_factory() as session:
            for key, business_id in (
                ("own", TEST_BUSINESS_ID),
                ("other", OTHER_BUSINESS_ID),
            ):
                service = Service(
                    business_id=business_id, name="Corte", duration_minutes=30
                )
                customer = Client(business_id=business_id, name=key)
                session.add_all([service, customer])
                await session.flush()
                ids[key] = {"service_id": service.id, "client_id": customer.id}
            await session.commit()
        body = {**ids["own"], foreign: ids["other"][foreign]}
        token = await login_as(client)

        resp = await client.post(
            f"/api/v1/business/{TEST_BUSINESS_ID}/appointments",
            json={
                **{k: str(v) for k, v in body.items()},
                "start_at": "2026-01-05T09:00:00Z",
            },
            headers=auth_header(token),
        )

        assert resp.status_code == 409


@pytest.mark.asyncio
class TestNoSecretsEndpoint:
    async def test_llm_key_is_not_served(self, client, monkeypatch):
        monkeypatch.setattr(settings, "GLM4_API_KEY", "server-secret")

        resp = await client.get("/api/v1/config/llm")

        assert resp.status_code == 404
        assert "server-secret" not in resp.text


class TestWebSocketAuth:
    @pytest.mark.parametrize(
        "first_message",
        [
            {"event": "ping"},
            {"type": "auth"},
            {"type": "auth", "token": "not-a-jwt"},
            {
                "type": "auth",
                "token": create_access_token({"sub": str(OTHER_BUSINESS_ID)}),
            },
        ],
        ids=["no-auth", "no-token", "bad-token", "other-business"],
    )
    def test_stranger_gets_no_events(self, first_message):
        bid = str(TEST_BUSINESS_ID)
        with TestClient(app).websocket_connect(f"/ws/business/{bid}") as ws:
            ws.send_json(first_message)
            ws.portal.call(manager.broadcast_to_business, bid, {"type": "secret"})

            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()

        assert exc.value.code == 1008

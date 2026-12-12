"""WebSocket manager and endpoint for real-time appointment broadcasts."""

from __future__ import annotations

import asyncio

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business

router = APIRouter()

AUTH_TIMEOUT_SECONDS = 10


class ConnectionManager:
    """Track WebSocket connections per business and broadcast messages."""

    def __init__(self) -> None:
        self.connections: dict[str, set[WebSocket]] = {}

    async def connect(self, business_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.register(business_id, ws)

    def register(self, business_id: str, ws: WebSocket) -> None:
        """Subscribe an already accepted socket to a business's events."""
        if business_id not in self.connections:
            self.connections[business_id] = set()
        self.connections[business_id].add(ws)

    def disconnect(self, business_id: str, ws: WebSocket) -> None:
        if business_id not in self.connections:
            return
        self.connections[business_id].discard(ws)
        if not self.connections[business_id]:
            del self.connections[business_id]

    async def broadcast_to_business(self, business_id: str, message: dict) -> None:
        """Send JSON message to all connected clients of a business."""
        if business_id not in self.connections:
            return
        dead: set[WebSocket] = set()
        for ws in self.connections[business_id]:
            try:
                await ws.send_json(message)
            except Exception:
                dead.add(ws)
        for ws in dead:
            self.connections[business_id].discard(ws)


manager = ConnectionManager()


async def _is_owner(websocket: WebSocket, business_id: str, db: AsyncSession) -> bool:
    """Check that the first message carries an access token for *business_id*."""
    try:
        message = await asyncio.wait_for(websocket.receive_json(), AUTH_TIMEOUT_SECONDS)
        business = await get_current_business(str(message["token"]), db)
    except (asyncio.TimeoutError, KeyError, TypeError, ValueError, HTTPException):
        return False
    finally:
        # Do not hold a pooled connection for the lifetime of the socket.
        await db.close()
    return str(business.id) == business_id


@router.websocket("/ws/business/{business_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    business_id: str,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Stream a business's events to its owner.

    The first client message must be {"type": "auth", "token": <access token>}.
    It travels as a message, not in the URL, so it stays out of access logs.
    """
    await websocket.accept()
    try:
        if not await _is_owner(websocket, business_id, db):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        manager.register(business_id, websocket)
        await websocket.send_json({"type": "auth_ok"})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(business_id, websocket)

"""WebSocket manager and endpoint for real-time appointment broadcasts."""
from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


class ConnectionManager:
    """Track WebSocket connections per business and broadcast messages."""

    def __init__(self) -> None:
        self.connections: dict[str, set[WebSocket]] = {}

    async def connect(self, business_id: str, ws: WebSocket) -> None:
        await ws.accept()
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


@router.websocket("/ws/business/{business_id}")
async def websocket_endpoint(websocket: WebSocket, business_id: str) -> None:
    await manager.connect(business_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(business_id, websocket)

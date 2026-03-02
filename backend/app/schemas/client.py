"""Pydantic schemas for client endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class ClientResponse(BaseModel):
    id: uuid.UUID
    name: str
    telegram_id: int | None
    phone: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ClientListResponse(BaseModel):
    items: list[ClientResponse]
    total: int
    page: int
    size: int

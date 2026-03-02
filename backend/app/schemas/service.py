"""Pydantic schemas for service endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ServiceCreate(BaseModel):
    name: str
    duration_minutes: int = Field(gt=0)
    price: float | None = None


class ServiceUpdate(BaseModel):
    name: str | None = None
    duration_minutes: int | None = Field(default=None, gt=0)
    price: float | None = None
    is_active: bool | None = None


class ServiceResponse(BaseModel):
    id: uuid.UUID
    name: str
    duration_minutes: int
    price: float | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}

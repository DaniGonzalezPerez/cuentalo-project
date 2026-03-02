"""Pydantic schemas for appointment and availability endpoints."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel


class AppointmentCreate(BaseModel):
    client_id: uuid.UUID | None = None
    service_id: uuid.UUID
    start_at: datetime  # ISO 8601 with timezone
    source: str = "manual"
    notes: str | None = None


class AppointmentResponse(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    client_id: uuid.UUID | None
    service_id: uuid.UUID | None
    start_at: datetime
    end_at: datetime
    status: str
    source: str
    reminder_sent: bool
    cancelled_at: datetime | None
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AppointmentReschedule(BaseModel):
    start_at: datetime


class AvailableSlot(BaseModel):
    start: str  # HH:MM
    end: str  # HH:MM

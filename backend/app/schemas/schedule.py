"""Pydantic schemas for schedule endpoints."""
from __future__ import annotations

import uuid

from pydantic import BaseModel, Field, model_validator


class ScheduleSlot(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    start_time: str
    end_time: str

    @model_validator(mode="after")
    def validate_time_order(self) -> ScheduleSlot:
        if self.end_time <= self.start_time:
            msg = "end_time must be after start_time"
            raise ValueError(msg)
        return self


class ScheduleUpdate(BaseModel):
    slots: list[ScheduleSlot]


class ScheduleResponse(BaseModel):
    id: uuid.UUID
    day_of_week: int
    start_time: str
    end_time: str

    model_config = {"from_attributes": True}

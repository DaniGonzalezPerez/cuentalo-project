"""Schedule model -- weekly availability slots for a business."""
from __future__ import annotations

import uuid
from datetime import time

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base


class Schedule(Base):
    __tablename__ = "schedules"

    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_schedules_time_order"),
        Index("idx_schedules_business_day", "business_id", "day_of_week"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)

    # Relationships
    business = relationship("Business", back_populates="schedules")

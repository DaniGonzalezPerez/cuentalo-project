"""Appointment model -- booked time slots."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base

# Enum types
appointment_status = Enum(
    "confirmed", "cancelled", "completed",
    name="appointment_status",
)
appointment_source = Enum(
    "telegram", "manual", "web",
    name="appointment_source",
)


class Appointment(Base):
    __tablename__ = "appointments"

    __table_args__ = (
        Index("idx_appointments_business_date", "business_id", "start_at"),
        Index(
            "idx_appointments_reminder",
            "reminder_sent",
            "start_at",
            postgresql_where=text("status = 'confirmed'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    client_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("clients.id", ondelete="SET NULL"), nullable=True
    )
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    end_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[str] = mapped_column(
        appointment_status, default="confirmed", nullable=False
    )
    source: Mapped[str] = mapped_column(
        appointment_source, default="manual", nullable=False
    )
    reminder_sent: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    business = relationship("Business", back_populates="appointments")
    client = relationship("Client", back_populates="appointments")
    service = relationship("Service")

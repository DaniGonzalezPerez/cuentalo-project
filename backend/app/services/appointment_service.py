"""Appointment business logic -- create, cancel, complete."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.ws import manager
from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.service import Service


def _build_event_payload(appointment: Appointment) -> dict:
    """Build a dict payload for WebSocket broadcast from an Appointment."""
    return {
        "appointment_id": str(appointment.id),
        "client_id": str(appointment.client_id) if appointment.client_id else None,
        "service_id": str(appointment.service_id) if appointment.service_id else None,
        "start_at": appointment.start_at.isoformat(),
        "end_at": appointment.end_at.isoformat(),
        "status": appointment.status,
    }


async def create_appointment(
    db: AsyncSession,
    business_id: uuid.UUID,
    service_id: uuid.UUID,
    start_at: datetime,
    client_id: uuid.UUID | None = None,
    source: str = "manual",
    notes: str | None = None,
) -> Appointment:
    """Create a confirmed appointment, raising ValueError on overlap."""
    # Load service to compute end_at. Both ids come from the caller, so they
    # must belong to this business.
    result = await db.execute(
        select(Service).where(
            Service.id == service_id, Service.business_id == business_id
        )
    )
    service = result.scalar_one_or_none()
    if service is None:
        raise ValueError("Service not found")

    if client_id is not None:
        client = await db.get(Client, client_id)
        if client is None or client.business_id != business_id:
            raise ValueError("Client not found")

    end_at = start_at + timedelta(minutes=service.duration_minutes)

    # Check overlap with existing confirmed appointments for this business
    result = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.business_id == business_id,
                Appointment.status == "confirmed",
                Appointment.start_at < end_at,
                Appointment.end_at > start_at,
            )
        )
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        raise ValueError("Time slot is already booked")

    appointment = Appointment(
        business_id=business_id,
        client_id=client_id,
        service_id=service_id,
        start_at=start_at,
        end_at=end_at,
        status="confirmed",
        source=source,
        notes=notes,
    )
    db.add(appointment)
    await db.flush()
    await db.refresh(appointment)

    await manager.broadcast_to_business(
        str(business_id),
        {"type": "new_appointment", "payload": _build_event_payload(appointment)},
    )

    return appointment


async def _get_appointment_or_raise(
    db: AsyncSession,
    appointment_id: uuid.UUID,
    business_id: uuid.UUID,
) -> Appointment:
    """Load appointment, verify ownership. Raises LookupError / PermissionError."""
    result = await db.execute(
        select(Appointment).where(Appointment.id == appointment_id)
    )
    appointment = result.scalar_one_or_none()
    if appointment is None:
        raise LookupError("Appointment not found")
    if appointment.business_id != business_id:
        raise PermissionError("Access denied")
    return appointment


async def cancel_appointment(
    db: AsyncSession,
    appointment_id: uuid.UUID,
    business_id: uuid.UUID,
) -> Appointment:
    """Cancel an appointment."""
    appointment = await _get_appointment_or_raise(db, appointment_id, business_id)
    appointment.status = "cancelled"
    appointment.cancelled_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(appointment)

    await manager.broadcast_to_business(
        str(business_id),
        {"type": "cancelled", "payload": _build_event_payload(appointment)},
    )

    return appointment


async def reschedule_appointment(
    db: AsyncSession,
    appointment_id: uuid.UUID,
    new_start_at: datetime,
    business_id: uuid.UUID,
) -> Appointment:
    """Reschedule a confirmed appointment to a new start time."""
    appointment = await _get_appointment_or_raise(db, appointment_id, business_id)
    if appointment.status != "confirmed":
        raise ValueError("Only confirmed appointments can be rescheduled")

    # Load service to compute new end_at
    result = await db.execute(
        select(Service).where(Service.id == appointment.service_id)
    )
    service = result.scalar_one_or_none()
    if service is None:
        raise ValueError("Service not found")

    new_end_at = new_start_at + timedelta(minutes=service.duration_minutes)

    # Check overlap excluding this appointment
    result = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.business_id == business_id,
                Appointment.status == "confirmed",
                Appointment.id != appointment_id,
                Appointment.start_at < new_end_at,
                Appointment.end_at > new_start_at,
            )
        )
    )
    if result.scalar_one_or_none() is not None:
        raise ValueError("Time slot is already booked")

    appointment.start_at = new_start_at
    appointment.end_at = new_end_at
    await db.flush()
    await db.refresh(appointment)

    await manager.broadcast_to_business(
        str(business_id),
        {"type": "appointment_rescheduled", "payload": _build_event_payload(appointment)},
    )

    return appointment


async def complete_appointment(
    db: AsyncSession,
    appointment_id: uuid.UUID,
    business_id: uuid.UUID,
) -> Appointment:
    """Mark an appointment as completed."""
    appointment = await _get_appointment_or_raise(db, appointment_id, business_id)
    appointment.status = "completed"
    await db.flush()
    await db.refresh(appointment)

    await manager.broadcast_to_business(
        str(business_id),
        {"type": "completed", "payload": _build_event_payload(appointment)},
    )

    return appointment

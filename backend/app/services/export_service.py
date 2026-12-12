"""Export service -- builds one business's appointments as rows or CSV."""

from __future__ import annotations

import csv
import io
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.appointment import Appointment


def _row(appt: Appointment) -> dict:
    """Flatten an appointment + its relations into a single dict."""
    service = appt.service
    client = appt.client
    return {
        "appointment_id": str(appt.id),
        "status": appt.status,
        "source": appt.source,
        "service_name": service.name if service else "",
        "service_duration_min": service.duration_minutes if service else "",
        "service_price": float(service.price) if service and service.price else "",
        "client_name": client.name if client else "",
        "client_phone": client.phone or "" if client else "",
        "client_telegram_id": client.telegram_id if client else "",
        "start_at": appt.start_at.isoformat() if appt.start_at else "",
        "end_at": appt.end_at.isoformat() if appt.end_at else "",
        "notes": appt.notes or "",
        "created_at": appt.created_at.isoformat() if appt.created_at else "",
        "cancelled_at": appt.cancelled_at.isoformat() if appt.cancelled_at else "",
    }


async def get_export_rows(db: AsyncSession, business_id: uuid.UUID) -> list[dict]:
    """Return every appointment of *business_id*, oldest first."""
    result = await db.execute(
        select(Appointment)
        .where(Appointment.business_id == business_id)
        .options(
            selectinload(Appointment.service),
            selectinload(Appointment.client),
        )
        .order_by(Appointment.start_at)
    )
    return [_row(a) for a in result.scalars().all()]


def rows_to_csv(rows: list[dict]) -> str:
    """Render rows as CSV text; empty string when there are none."""
    if not rows:
        return ""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()

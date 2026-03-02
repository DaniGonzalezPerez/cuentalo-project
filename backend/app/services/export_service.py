"""Export service -- dumps all appointments to CSV and JSON files."""
from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.service import Service

logger = logging.getLogger(__name__)

DATA_DIR = Path("/data/exports")


def _ensure_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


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


async def export_all_appointments(db: AsyncSession) -> tuple[Path, Path]:
    """Query all appointments with joins and write to CSV + JSON.

    Returns (csv_path, json_path).
    """
    _ensure_dir()

    result = await db.execute(
        select(Appointment)
        .options(
            selectinload(Appointment.service),
            selectinload(Appointment.client),
        )
        .order_by(Appointment.start_at)
    )
    appointments = result.scalars().all()

    rows = [_row(a) for a in appointments]

    # JSON
    json_path = DATA_DIR / "appointments.json"
    json_path.write_text(
        json.dumps(rows, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # CSV
    csv_path = DATA_DIR / "appointments.csv"
    if rows:
        fieldnames = list(rows[0].keys())
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    else:
        csv_path.write_text("", encoding="utf-8")

    timestamp = datetime.now(timezone.utc).isoformat()
    logger.info("Exported %d appointments at %s", len(rows), timestamp)

    return csv_path, json_path

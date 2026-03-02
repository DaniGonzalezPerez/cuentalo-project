"""CRUD endpoints for closed days and client notification."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business
from backend.app.models.appointment import Appointment
from backend.app.models.client import Client
from backend.app.models.closed_day import ClosedDay

router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas (local -- simple enough to not warrant a separate module)
# ---------------------------------------------------------------------------

class ClosedDayCreate(BaseModel):
    date: date
    reason: str | None = None


class ClosedDayResponse(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    date: date
    reason: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class NotifyResult(BaseModel):
    notified: int


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _send_telegram_message(token: str, chat_id: int, text: str) -> None:
    """Fire-and-forget Telegram sendMessage call via httpx."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    async with httpx.AsyncClient(timeout=10) as client:
        await client.post(url, json={"chat_id": chat_id, "text": text})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/business/{business_id}/closed-days",
    response_model=list[ClosedDayResponse],
)
async def list_closed_days(
    business_id: uuid.UUID,
    current=Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> list[ClosedDayResponse]:
    if business_id != current.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    today = datetime.now(timezone.utc).date()
    result = await db.execute(
        select(ClosedDay)
        .where(
            and_(
                ClosedDay.business_id == business_id,
                ClosedDay.date >= today,
            )
        )
        .order_by(ClosedDay.date)
    )
    return [ClosedDayResponse.model_validate(r) for r in result.scalars().all()]


@router.post(
    "/business/{business_id}/closed-days",
    response_model=ClosedDayResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_closed_day(
    business_id: uuid.UUID,
    body: ClosedDayCreate,
    current=Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> ClosedDayResponse:
    if business_id != current.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Check for existing closed day on same date
    existing = await db.execute(
        select(ClosedDay).where(
            and_(
                ClosedDay.business_id == business_id,
                ClosedDay.date == body.date,
            )
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Closed day already exists for this date",
        )

    closed_day = ClosedDay(
        business_id=business_id,
        date=body.date,
        reason=body.reason,
    )
    db.add(closed_day)
    await db.flush()
    await db.refresh(closed_day)
    return ClosedDayResponse.model_validate(closed_day)


@router.delete(
    "/business/{business_id}/closed-days/{closed_date}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_closed_day(
    business_id: uuid.UUID,
    closed_date: date,
    current=Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> Response:
    if business_id != current.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    result = await db.execute(
        select(ClosedDay).where(
            and_(
                ClosedDay.business_id == business_id,
                ClosedDay.date == closed_date,
            )
        )
    )
    closed_day = result.scalar_one_or_none()
    if closed_day is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Closed day not found")

    await db.delete(closed_day)
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/business/{business_id}/closed-days/{closed_date}/notify",
    response_model=NotifyResult,
)
async def notify_closed_day(
    business_id: uuid.UUID,
    closed_date: date,
    current=Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> NotifyResult:
    """Cancel all confirmed appointments on closed_date and notify clients via Telegram."""
    if business_id != current.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Verify the day is actually marked closed
    result = await db.execute(
        select(ClosedDay).where(
            and_(
                ClosedDay.business_id == business_id,
                ClosedDay.date == closed_date,
            )
        )
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Closed day not found")

    day_start = datetime.combine(closed_date, time.min, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    result = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.business_id == business_id,
                Appointment.status == "confirmed",
                Appointment.start_at >= day_start,
                Appointment.start_at < day_end,
            )
        )
    )
    appointments = result.scalars().all()

    notified = 0
    token = settings.TELEGRAM_BOT_TOKEN
    formatted_date = closed_date.strftime("%d/%m/%Y")
    message = (
        f"Tu cita del {formatted_date} ha sido cancelada. "
        "El negocio está cerrado ese día. "
        "Puedes reservar otro día con /reservar"
    )

    for appointment in appointments:
        # Cancel the appointment
        appointment.status = "cancelled"
        appointment.cancelled_at = datetime.now(timezone.utc)

        # Notify the client if they have a telegram_id
        if appointment.client_id and token:
            client_result = await db.execute(
                select(Client).where(Client.id == appointment.client_id)
            )
            client = client_result.scalar_one_or_none()
            if client is not None and client.telegram_id is not None:
                try:
                    await _send_telegram_message(token, client.telegram_id, message)
                    notified += 1
                except Exception:
                    pass  # notification is best-effort

    await db.flush()
    return NotifyResult(notified=notified)

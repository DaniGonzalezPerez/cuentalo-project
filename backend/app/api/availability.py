"""Availability endpoint -- query open time slots."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business
from backend.app.models.business import Business
from backend.app.schemas.appointment import AvailableSlot
from backend.app.services.availability import get_available_slots

router = APIRouter()


@router.get(
    "/business/{business_id}/availability",
    response_model=list[AvailableSlot],
)
async def availability(
    business_id: uuid.UUID,
    date: date = Query(...),
    service_id: uuid.UUID = Query(...),
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> list[AvailableSlot]:
    if business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    slots = await get_available_slots(db, business_id, date, service_id)
    return [AvailableSlot(**s) for s in slots]

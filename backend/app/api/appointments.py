"""CRUD endpoints for appointments."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business
from backend.app.models.appointment import Appointment
from backend.app.models.business import Business
from backend.app.schemas.appointment import AppointmentCreate, AppointmentReschedule, AppointmentResponse
from backend.app.services.appointment_service import (
    cancel_appointment,
    complete_appointment,
    create_appointment,
    reschedule_appointment,
)

router = APIRouter()


def _verify_ownership(business_id: uuid.UUID, current: Business) -> None:
    if business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )


@router.get(
    "/business/{business_id}/appointments",
    response_model=list[AppointmentResponse],
)
async def list_appointments(
    business_id: uuid.UUID,
    date: date = Query(...),
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> list[AppointmentResponse]:
    _verify_ownership(business_id, current)

    day_start = datetime.combine(date, time.min, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    result = await db.execute(
        select(Appointment)
        .where(
            and_(
                Appointment.business_id == business_id,
                Appointment.start_at >= day_start,
                Appointment.start_at < day_end,
            )
        )
        .order_by(Appointment.start_at)
    )
    appointments = result.scalars().all()
    return [AppointmentResponse.model_validate(a) for a in appointments]


@router.post(
    "/business/{business_id}/appointments",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_appointment_endpoint(
    business_id: uuid.UUID,
    body: AppointmentCreate,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> AppointmentResponse:
    _verify_ownership(business_id, current)

    try:
        appointment = await create_appointment(
            db=db,
            business_id=business_id,
            service_id=body.service_id,
            start_at=body.start_at,
            client_id=body.client_id,
            source=body.source,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    return AppointmentResponse.model_validate(appointment)


@router.patch(
    "/appointments/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
)
async def reschedule_appointment_endpoint(
    appointment_id: uuid.UUID,
    body: AppointmentReschedule,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> AppointmentResponse:
    try:
        appointment = await reschedule_appointment(
            db, appointment_id, body.start_at, current.id
        )
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found",
        )
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )
    return AppointmentResponse.model_validate(appointment)


@router.patch(
    "/appointments/{appointment_id}/cancel",
    response_model=AppointmentResponse,
)
async def cancel_appointment_endpoint(
    appointment_id: uuid.UUID,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> AppointmentResponse:
    try:
        appointment = await cancel_appointment(db, appointment_id, current.id)
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found",
        )
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    return AppointmentResponse.model_validate(appointment)


@router.patch(
    "/appointments/{appointment_id}/complete",
    response_model=AppointmentResponse,
)
async def complete_appointment_endpoint(
    appointment_id: uuid.UUID,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> AppointmentResponse:
    try:
        appointment = await complete_appointment(db, appointment_id, current.id)
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found",
        )
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    return AppointmentResponse.model_validate(appointment)

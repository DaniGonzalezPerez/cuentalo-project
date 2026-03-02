"""CRUD endpoints for schedules."""
from __future__ import annotations

import uuid
from datetime import time as dt_time

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business
from backend.app.models.business import Business
from backend.app.models.schedule import Schedule
from backend.app.schemas.schedule import ScheduleResponse, ScheduleUpdate

router = APIRouter()


def _verify_ownership(business_id: uuid.UUID, current: Business) -> None:
    if business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )


def _time_to_str(t: dt_time) -> str:
    """Format a time object as HH:MM."""
    return t.strftime("%H:%M")


def _schedule_to_response(s: Schedule) -> ScheduleResponse:
    return ScheduleResponse(
        id=s.id,
        day_of_week=s.day_of_week,
        start_time=_time_to_str(s.start_time),
        end_time=_time_to_str(s.end_time),
    )


@router.get(
    "/business/{business_id}/schedules",
    response_model=list[ScheduleResponse],
)
async def list_schedules(
    business_id: uuid.UUID,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> list[ScheduleResponse]:
    _verify_ownership(business_id, current)
    result = await db.execute(
        select(Schedule)
        .where(Schedule.business_id == business_id)
        .order_by(Schedule.day_of_week, Schedule.start_time)
    )
    schedules = result.scalars().all()
    return [_schedule_to_response(s) for s in schedules]


@router.put(
    "/business/{business_id}/schedules",
    response_model=list[ScheduleResponse],
)
async def replace_schedules(
    business_id: uuid.UUID,
    body: ScheduleUpdate,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> list[ScheduleResponse]:
    _verify_ownership(business_id, current)

    # Delete all existing schedule rows for this business
    await db.execute(
        delete(Schedule).where(Schedule.business_id == business_id)
    )

    # Insert new slots
    new_schedules: list[Schedule] = []
    for slot in body.slots:
        h_start, m_start = map(int, slot.start_time.split(":"))
        h_end, m_end = map(int, slot.end_time.split(":"))
        schedule = Schedule(
            business_id=business_id,
            day_of_week=slot.day_of_week,
            start_time=dt_time(h_start, m_start),
            end_time=dt_time(h_end, m_end),
        )
        db.add(schedule)
        new_schedules.append(schedule)

    await db.flush()
    for s in new_schedules:
        await db.refresh(s)

    return [_schedule_to_response(s) for s in new_schedules]

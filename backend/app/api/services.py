"""CRUD endpoints for services."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business
from backend.app.models.business import Business
from backend.app.models.service import Service
from backend.app.schemas.service import ServiceCreate, ServiceResponse, ServiceUpdate

router = APIRouter()


def _verify_ownership(business_id: uuid.UUID, current: Business) -> None:
    """Raise 403 if business_id does not match the authenticated business."""
    if business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )


@router.get(
    "/business/{business_id}/services",
    response_model=list[ServiceResponse],
)
async def list_services(
    business_id: uuid.UUID,
    include_inactive: bool = Query(False),
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> list[ServiceResponse]:
    _verify_ownership(business_id, current)
    stmt = select(Service).where(Service.business_id == business_id)
    if not include_inactive:
        stmt = stmt.where(Service.is_active.is_(True))
    result = await db.execute(stmt)
    services = result.scalars().all()
    return [ServiceResponse.model_validate(s) for s in services]


@router.post(
    "/business/{business_id}/services",
    response_model=ServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_service(
    business_id: uuid.UUID,
    body: ServiceCreate,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> ServiceResponse:
    _verify_ownership(business_id, current)
    service = Service(
        business_id=business_id,
        name=body.name,
        duration_minutes=body.duration_minutes,
        price=body.price,
    )
    db.add(service)
    await db.flush()
    await db.refresh(service)
    return ServiceResponse.model_validate(service)


async def _get_service_or_404(
    service_id: uuid.UUID,
    db: AsyncSession,
) -> Service:
    result = await db.execute(select(Service).where(Service.id == service_id))
    service = result.scalar_one_or_none()
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found",
        )
    return service


@router.patch(
    "/services/{service_id}",
    response_model=ServiceResponse,
)
async def update_service(
    service_id: uuid.UUID,
    body: ServiceUpdate,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> ServiceResponse:
    service = await _get_service_or_404(service_id, db)
    if service.business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(service, field, value)
    await db.flush()
    await db.refresh(service)
    return ServiceResponse.model_validate(service)


@router.delete(
    "/services/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_service(
    service_id: uuid.UUID,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> Response:
    service = await _get_service_or_404(service_id, db)
    if service.business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    service.is_active = False
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

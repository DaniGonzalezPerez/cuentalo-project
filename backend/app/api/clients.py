"""CRUD endpoints for clients."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business
from backend.app.models.business import Business
from backend.app.models.client import Client
from backend.app.schemas.client import ClientListResponse, ClientResponse

router = APIRouter()


def _verify_ownership(business_id: uuid.UUID, current: Business) -> None:
    if business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )


@router.get(
    "/business/{business_id}/clients",
    response_model=ClientListResponse,
)
async def list_clients(
    business_id: uuid.UUID,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> ClientListResponse:
    _verify_ownership(business_id, current)

    # Total count
    count_result = await db.execute(
        select(func.count()).select_from(Client).where(
            Client.business_id == business_id,
        )
    )
    total = count_result.scalar_one()

    # Paginated items
    offset = (page - 1) * size
    result = await db.execute(
        select(Client)
        .where(Client.business_id == business_id)
        .order_by(Client.created_at)
        .offset(offset)
        .limit(size)
    )
    clients = result.scalars().all()

    return ClientListResponse(
        items=[ClientResponse.model_validate(c) for c in clients],
        total=total,
        page=page,
        size=size,
    )


@router.get(
    "/clients/{client_id}",
    response_model=ClientResponse,
)
async def get_client(
    client_id: uuid.UUID,
    current: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
) -> ClientResponse:
    result = await db.execute(select(Client).where(Client.id == client_id))
    client_obj = result.scalar_one_or_none()
    if client_obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )
    if client_obj.business_id != current.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    return ClientResponse.model_validate(client_obj)

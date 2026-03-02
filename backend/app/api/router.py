"""Aggregate API router."""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.appointments import router as appointments_router
from backend.app.api.auth import router as auth_router
from backend.app.api.availability import router as availability_router
from backend.app.api.clients import router as clients_router
from backend.app.api.closed_days import router as closed_days_router
from backend.app.api.schedules import router as schedules_router
from backend.app.api.config import router as config_router
from backend.app.api.export import router as export_router
from backend.app.api.services import router as services_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(config_router, tags=["config"])
api_router.include_router(export_router, tags=["export"])
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(services_router, tags=["services"])
api_router.include_router(schedules_router, tags=["schedules"])
api_router.include_router(clients_router, tags=["clients"])
api_router.include_router(appointments_router, tags=["appointments"])
api_router.include_router(availability_router, tags=["availability"])
api_router.include_router(closed_days_router, tags=["closed-days"])

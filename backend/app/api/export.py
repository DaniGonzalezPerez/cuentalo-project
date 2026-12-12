"""Export endpoints -- download appointments as CSV or JSON."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_business
from backend.app.models.business import Business
from backend.app.services.export_service import get_export_rows, rows_to_csv

router = APIRouter()


@router.get("/export/appointments")
async def export_appointments(
    fmt: str = Query("json", regex="^(json|csv)$"),
    business: Business = Depends(get_current_business),
    db: AsyncSession = Depends(get_db),
):
    """Export the logged-in business's appointments as CSV or JSON.

    Query params:
      fmt=json (default) or fmt=csv
    """
    rows = await get_export_rows(db, business.id)

    if fmt == "csv":
        return Response(
            rows_to_csv(rows),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="appointments.csv"'},
        )

    return JSONResponse(content=rows)

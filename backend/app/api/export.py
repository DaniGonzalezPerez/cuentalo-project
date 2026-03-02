"""Export endpoints -- download appointments as CSV or JSON."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.services.export_service import export_all_appointments

router = APIRouter()


@router.get("/export/appointments")
async def export_appointments(
    fmt: str = Query("json", regex="^(json|csv)$"),
    db: AsyncSession = Depends(get_db),
):
    """Export all appointments as CSV or JSON file.

    Query params:
      fmt=json (default) or fmt=csv
    """
    csv_path, json_path = await export_all_appointments(db)

    if fmt == "csv":
        return FileResponse(
            str(csv_path),
            media_type="text/csv",
            filename="appointments.csv",
        )

    # Return JSON inline (viewable in browser)
    import json

    data = json.loads(json_path.read_text(encoding="utf-8"))
    return JSONResponse(content=data)

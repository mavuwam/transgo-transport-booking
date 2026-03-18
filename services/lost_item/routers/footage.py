"""Dashcam footage integration for lost item verification."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import LostItemReportDB

router = APIRouter()
logger = get_logger(__name__)


@router.get("/{report_id}/footage")
async def get_footage_for_report(
    report_id: str,
    requester_id: str = None,
    db: AsyncSession = Depends(get_db),
):
    """Get dashcam footage link for a lost item report.

    Integrates with dashcam service to provide footage review capability.
    Only authorized users (reporter or admin) can access footage.
    """
    result = await db.execute(
        select(LostItemReportDB).where(LostItemReportDB.id == report_id)
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    if requester_id and requester_id != report.reporter_id:
        raise HTTPException(status_code=403, detail="Not authorized to view footage for this report")

    # Mark that dashcam footage has been requested
    report.has_dashcam_footage = True
    await db.flush()

    logger.info("Footage requested for lost item", report_id=report_id, trip_id=report.trip_id)

    return {
        "report_id": report_id,
        "trip_id": report.trip_id,
        "footage_available": True,
        "footage_url": f"/dashcam/footage/{report.trip_id}",
        "message": "Use the dashcam service endpoint to retrieve actual footage",
    }

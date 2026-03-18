"""Lost item reporting and management endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import LostItemReportDB
from ..schemas import (
    LostItemReportRequest,
    LostItemReportResponse,
    ItemFoundRequest,
    ReturnCoordinationRequest,
)

router = APIRouter()
logger = get_logger(__name__)

VALID_CATEGORIES = {"phone", "wallet", "bag", "clothing", "electronics", "keys", "documents", "other"}
VALID_CONTACT_PREFS = {"in_app", "email", "phone"}
VALID_STATUSES = {"reported", "found", "in_transit", "returned", "not_found"}


def _report_to_response(r: LostItemReportDB) -> LostItemReportResponse:
    return LostItemReportResponse(
        id=r.id,
        trip_id=r.trip_id,
        reporter_id=r.reporter_id,
        driver_id=r.driver_id,
        item_description=r.item_description,
        item_category=r.item_category,
        contact_preference=r.contact_preference,
        status=r.status,
        driver_notified_at=r.driver_notified_at,
        found_at=r.found_at,
        returned_at=r.returned_at,
        closed_at=r.closed_at,
        closure_reason=r.closure_reason,
        return_notes=r.return_notes,
        has_dashcam_footage=r.has_dashcam_footage,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


@router.post("/report", response_model=LostItemReportResponse, status_code=201)
async def report_lost_item(
    request: LostItemReportRequest,
    db: AsyncSession = Depends(get_db),
):
    """Report a lost item after a trip."""
    if request.item_category not in VALID_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Invalid category. Must be one of: {VALID_CATEGORIES}")

    if request.contact_preference not in VALID_CONTACT_PREFS:
        raise HTTPException(status_code=400, detail=f"Invalid contact preference. Must be one of: {VALID_CONTACT_PREFS}")

    report_id = str(uuid.uuid4())
    now = datetime.utcnow()

    report = LostItemReportDB(
        id=report_id,
        trip_id=request.trip_id,
        reporter_id=request.reporter_id,
        driver_id=request.driver_id,
        item_description=request.item_description,
        item_category=request.item_category,
        contact_preference=request.contact_preference,
        status="reported",
        driver_notified_at=now,  # Simulate immediate notification
        created_at=now,
        updated_at=now,
    )

    db.add(report)
    await db.flush()
    await db.refresh(report)

    logger.info("Lost item reported", report_id=report_id, trip_id=request.trip_id)
    return _report_to_response(report)


@router.get("/{report_id}", response_model=LostItemReportResponse)
async def get_report(report_id: str, db: AsyncSession = Depends(get_db)):
    """Get a lost item report by ID."""
    result = await db.execute(select(LostItemReportDB).where(LostItemReportDB.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return _report_to_response(report)


@router.post("/{report_id}/found", response_model=LostItemReportResponse)
async def mark_item_found(
    report_id: str,
    request: ItemFoundRequest,
    db: AsyncSession = Depends(get_db),
):
    """Mark a lost item as found by the driver."""
    result = await db.execute(select(LostItemReportDB).where(LostItemReportDB.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    if report.status not in ("reported",):
        raise HTTPException(status_code=400, detail=f"Cannot mark as found from status '{report.status}'")

    now = datetime.utcnow()
    report.status = "found"
    report.found_at = now
    report.return_notes = request.notes
    report.updated_at = now

    await db.flush()
    await db.refresh(report)

    logger.info("Item marked as found", report_id=report_id)
    return _report_to_response(report)


@router.post("/{report_id}/return", response_model=LostItemReportResponse)
async def coordinate_return(
    report_id: str,
    request: ReturnCoordinationRequest,
    db: AsyncSession = Depends(get_db),
):
    """Coordinate the return of a found item."""
    result = await db.execute(select(LostItemReportDB).where(LostItemReportDB.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    if report.status != "found":
        raise HTTPException(status_code=400, detail="Item must be in 'found' status to coordinate return")

    report.status = "in_transit"
    report.return_notes = f"Method: {request.return_method}. {request.notes or ''}"
    report.updated_at = datetime.utcnow()

    await db.flush()
    await db.refresh(report)

    logger.info("Return coordinated", report_id=report_id, method=request.return_method)
    return _report_to_response(report)


@router.post("/{report_id}/confirm-return", response_model=LostItemReportResponse)
async def confirm_return(report_id: str, db: AsyncSession = Depends(get_db)):
    """Confirm that a lost item has been returned."""
    result = await db.execute(select(LostItemReportDB).where(LostItemReportDB.id == report_id))
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    if report.status not in ("found", "in_transit"):
        raise HTTPException(status_code=400, detail="Item must be 'found' or 'in_transit' to confirm return")

    now = datetime.utcnow()
    report.status = "returned"
    report.returned_at = now
    report.closed_at = now
    report.closure_reason = "Item returned to owner"
    report.updated_at = now

    await db.flush()
    await db.refresh(report)

    logger.info("Item returned", report_id=report_id)
    return _report_to_response(report)

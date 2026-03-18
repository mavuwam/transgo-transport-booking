"""Lost item search and auto-close endpoints."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import LostItemReportDB
from ..schemas import (
    LostItemReportResponse,
    LostItemSearchResponse,
    AutoCloseResponse,
)

router = APIRouter()
logger = get_logger(__name__)

REPORT_RETENTION_DAYS = 90
AUTO_CLOSE_DAYS = 7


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


@router.get("/search", response_model=LostItemSearchResponse)
async def search_lost_items(
    query: str = Query(None, description="Text search in description"),
    status: str = Query(None),
    category: str = Query(None),
    reporter_id: str = Query(None),
    driver_id: str = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Search lost item reports with filtering and pagination."""
    stmt = select(LostItemReportDB)

    if query:
        stmt = stmt.where(LostItemReportDB.item_description.ilike(f"%{query}%"))
    if status:
        stmt = stmt.where(LostItemReportDB.status == status)
    if category:
        stmt = stmt.where(LostItemReportDB.item_category == category)
    if reporter_id:
        stmt = stmt.where(LostItemReportDB.reporter_id == reporter_id)
    if driver_id:
        stmt = stmt.where(LostItemReportDB.driver_id == driver_id)

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_result = await db.execute(count_stmt)
    total = total_result.scalar() or 0

    # Paginate
    stmt = stmt.order_by(LostItemReportDB.created_at.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(stmt)
    reports = result.scalars().all()

    return LostItemSearchResponse(
        items=[_report_to_response(r) for r in reports],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/auto-close", response_model=AutoCloseResponse)
async def auto_close_reports(db: AsyncSession = Depends(get_db)):
    """Auto-close reports older than 7 days that are still in 'reported' status."""
    cutoff = datetime.utcnow() - timedelta(days=AUTO_CLOSE_DAYS)
    now = datetime.utcnow()

    stmt = select(LostItemReportDB).where(
        LostItemReportDB.status == "reported",
        LostItemReportDB.created_at < cutoff,
    )
    result = await db.execute(stmt)
    reports = result.scalars().all()

    closed_ids = []
    for report in reports:
        report.status = "not_found"
        report.closed_at = now
        report.closure_reason = "Auto-closed after 7 days - item not found"
        report.updated_at = now
        closed_ids.append(report.id)

    await db.flush()

    logger.info("Auto-close job completed", closed_count=len(closed_ids))
    return AutoCloseResponse(closed_count=len(closed_ids), report_ids=closed_ids)


@router.post("/cleanup-retention", response_model=dict)
async def cleanup_retention(db: AsyncSession = Depends(get_db)):
    """Remove closed reports older than 90 days."""
    cutoff = datetime.utcnow() - timedelta(days=REPORT_RETENTION_DAYS)

    stmt = select(LostItemReportDB).where(
        LostItemReportDB.status.in_(["returned", "not_found"]),
        LostItemReportDB.closed_at.isnot(None),
        LostItemReportDB.closed_at < cutoff,
    )
    result = await db.execute(stmt)
    reports = result.scalars().all()

    count = 0
    for report in reports:
        await db.delete(report)
        count += 1

    await db.flush()

    logger.info("Retention cleanup completed", removed_count=count)
    return {"removed_count": count}

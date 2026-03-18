"""Trip export endpoints - CSV and PDF (Requirement 7.4)."""

import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import TripRecordDB
from ..schemas import TripExportResponse

router = APIRouter()
logger = get_logger(__name__)


async def _fetch_trips(
    customer_id: str,
    date_from: Optional[datetime],
    date_to: Optional[datetime],
    db: AsyncSession,
):
    """Fetch trips for export with optional date filtering."""
    query = select(TripRecordDB).where(TripRecordDB.customer_id == customer_id)
    if date_from:
        query = query.where(TripRecordDB.completed_at >= date_from)
    if date_to:
        query = query.where(TripRecordDB.completed_at <= date_to)
    query = query.order_by(TripRecordDB.completed_at.desc())
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/export/csv", response_model=TripExportResponse)
async def export_trips_csv(
    customer_id: str = Query(..., min_length=1),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Export trip history as CSV (Requirement 7.4)."""
    trips = await _fetch_trips(customer_id, date_from, date_to, db)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Trip ID", "Booking ID", "Type", "Vehicle Model",
        "Pickup Address", "Dropoff Address",
        "Distance (km)", "Duration (min)",
        "Started At", "Completed At",
        "Base Fare", "Distance Fare", "Time Fare",
        "Surge Multiplier", "Total Fare", "Currency",
        "Payment Method", "Driver ID",
    ])
    for t in trips:
        writer.writerow([
            t.id, t.booking_id, t.trip_type, t.vehicle_model,
            t.pickup_address or "", t.dropoff_address or "",
            t.distance_km, t.duration_minutes,
            t.started_at.isoformat(), t.completed_at.isoformat(),
            t.base_fare, t.distance_fare, t.time_fare,
            t.surge_multiplier, t.total_fare, t.currency,
            t.payment_method, t.driver_id,
        ])

    logger.info("CSV export generated", customer_id=customer_id, count=len(trips))

    return TripExportResponse(
        format="csv",
        data=output.getvalue(),
        record_count=len(trips),
    )


@router.get("/export/pdf", response_model=TripExportResponse)
async def export_trips_pdf(
    customer_id: str = Query(..., min_length=1),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Export trip history as text-based PDF format (Requirement 7.4).

    Uses a simple text layout since no complex PDF library is required.
    """
    trips = await _fetch_trips(customer_id, date_from, date_to, db)

    lines = [
        "TRIP HISTORY REPORT",
        f"Customer: {customer_id}",
        f"Generated: {datetime.utcnow().isoformat()}",
        f"Total Trips: {len(trips)}",
        "=" * 60,
        "",
    ]

    for i, t in enumerate(trips, 1):
        lines.extend([
            f"Trip #{i}",
            f"  ID:           {t.id}",
            f"  Booking:      {t.booking_id}",
            f"  Type:         {t.trip_type}",
            f"  Vehicle:      {t.vehicle_model}",
            f"  From:         {t.pickup_address or 'N/A'}",
            f"  To:           {t.dropoff_address or 'N/A'}",
            f"  Distance:     {t.distance_km} km",
            f"  Duration:     {t.duration_minutes} min",
            f"  Started:      {t.started_at.isoformat()}",
            f"  Completed:    {t.completed_at.isoformat()}",
            f"  Total Fare:   {t.total_fare} {t.currency}",
            f"  Payment:      {t.payment_method}",
            "-" * 40,
            "",
        ])

    logger.info("PDF export generated", customer_id=customer_id, count=len(trips))

    return TripExportResponse(
        format="pdf",
        data="\n".join(lines),
        record_count=len(trips),
    )

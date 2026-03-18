"""Trip recording and history endpoints (Requirements 7.1, 7.2, 7.3)."""

import uuid
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import TripRecordDB
from ..schemas import TripHistoryResponse, TripRecordRequest, TripRecordResponse

router = APIRouter()
logger = get_logger(__name__)

RETENTION_YEARS = 7


@router.post("/record", response_model=TripRecordResponse, status_code=201)
async def record_trip(
    request: TripRecordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Record a completed trip (Requirement 7.1).

    Trip records are immutable once created.
    Stores timestamp, route, driver info, vehicle model, and cost.
    """
    # Check for duplicate booking_id
    existing = await db.execute(
        select(TripRecordDB).where(TripRecordDB.booking_id == request.booking_id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Trip already recorded for this booking")

    if request.completed_at <= request.started_at:
        raise HTTPException(status_code=400, detail="completed_at must be after started_at")

    trip_id = str(uuid.uuid4())
    retention_expires = datetime.utcnow() + timedelta(days=RETENTION_YEARS * 365)

    trip = TripRecordDB(
        id=trip_id,
        booking_id=request.booking_id,
        customer_id=request.customer_id,
        driver_id=request.driver_id,
        trip_type=request.trip_type,
        vehicle_model=request.vehicle.model,
        vehicle_plate=request.vehicle.license_plate,
        vehicle_year=request.vehicle.year,
        pickup_latitude=request.pickup_location.latitude,
        pickup_longitude=request.pickup_location.longitude,
        pickup_address=request.pickup_location.address,
        dropoff_latitude=request.dropoff_location.latitude,
        dropoff_longitude=request.dropoff_location.longitude,
        dropoff_address=request.dropoff_location.address,
        route_geometry=request.route_geometry,
        distance_km=request.distance_km,
        duration_minutes=request.duration_minutes,
        started_at=request.started_at,
        completed_at=request.completed_at,
        base_fare=request.base_fare,
        distance_fare=request.distance_fare,
        time_fare=request.time_fare,
        surge_multiplier=request.surge_multiplier,
        total_fare=request.total_fare,
        currency=request.currency,
        payment_method=request.payment_method,
        dashcam_footage_available=request.dashcam_footage_available,
        emergency_activated=request.emergency_activated,
        retention_expires_at=retention_expires,
    )

    db.add(trip)
    await db.flush()

    logger.info("Trip recorded", trip_id=trip_id, booking_id=request.booking_id)

    return TripRecordResponse(
        id=trip.id,
        booking_id=trip.booking_id,
        customer_id=trip.customer_id,
        driver_id=trip.driver_id,
        trip_type=trip.trip_type,
        vehicle_model=trip.vehicle_model,
        pickup_address=trip.pickup_address,
        dropoff_address=trip.dropoff_address,
        distance_km=trip.distance_km,
        duration_minutes=trip.duration_minutes,
        started_at=trip.started_at,
        completed_at=trip.completed_at,
        total_fare=trip.total_fare,
        currency=trip.currency,
        created_at=trip.created_at,
    )


@router.get("/history", response_model=TripHistoryResponse)
async def get_trip_history(
    customer_id: str = Query(..., min_length=1),
    trip_type: Optional[str] = Query(None, pattern=r"^(ride|parcel)$"),
    vehicle_model: Optional[str] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Get trip history in reverse chronological order (Requirements 7.2, 7.3).

    Supports filtering by date range, trip type, and vehicle model.
    """
    query = select(TripRecordDB).where(TripRecordDB.customer_id == customer_id)
    count_query = select(func.count()).select_from(TripRecordDB).where(
        TripRecordDB.customer_id == customer_id
    )

    if trip_type:
        query = query.where(TripRecordDB.trip_type == trip_type)
        count_query = count_query.where(TripRecordDB.trip_type == trip_type)
    if vehicle_model:
        query = query.where(TripRecordDB.vehicle_model == vehicle_model)
        count_query = count_query.where(TripRecordDB.vehicle_model == vehicle_model)
    if date_from:
        query = query.where(TripRecordDB.completed_at >= date_from)
        count_query = count_query.where(TripRecordDB.completed_at >= date_from)
    if date_to:
        query = query.where(TripRecordDB.completed_at <= date_to)
        count_query = count_query.where(TripRecordDB.completed_at <= date_to)

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Reverse chronological order (Requirement 7.2)
    query = query.order_by(TripRecordDB.completed_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    trips = result.scalars().all()

    return TripHistoryResponse(
        trips=[
            TripRecordResponse(
                id=t.id,
                booking_id=t.booking_id,
                customer_id=t.customer_id,
                driver_id=t.driver_id,
                trip_type=t.trip_type,
                vehicle_model=t.vehicle_model,
                pickup_address=t.pickup_address,
                dropoff_address=t.dropoff_address,
                distance_km=t.distance_km,
                duration_minutes=t.duration_minutes,
                started_at=t.started_at,
                completed_at=t.completed_at,
                total_fare=t.total_fare,
                currency=t.currency,
                created_at=t.created_at,
            )
            for t in trips
        ],
        total=total,
        limit=limit,
        offset=offset,
    )

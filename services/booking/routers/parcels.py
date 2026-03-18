"""Parcel delivery booking endpoints.

Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7
"""

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.enums import BookingStatus, TripType, VehicleModel
from shared.utils.logging import get_logger

from ..booking_utils import (
    estimate_arrival_minutes,
    estimate_price,
    generate_tracking_code,
    haversine_distance,
)
from ..models import BookingDB, DriverLocationDB, ParcelTrackingDB
from ..schemas import (
    BookingResponse,
    DeliveryConfirmRequest,
    LocationRequest,
    ParcelBookingRequest,
    ParcelTrackingResponse,
    ParcelTrackingUpdate,
    PickupConfirmRequest,
)

logger = get_logger(__name__)
router = APIRouter()


def _booking_to_response(b: BookingDB) -> BookingResponse:
    return BookingResponse(
        id=b.id,
        customer_id=b.customer_id,
        driver_id=b.driver_id,
        status=BookingStatus(b.status),
        trip_type=TripType(b.trip_type),
        vehicle_model=VehicleModel(b.vehicle_model),
        pickup_location=b.pickup_location,
        dropoff_location=b.dropoff_location,
        estimated_price=b.estimated_price,
        estimated_arrival_minutes=b.estimated_arrival_minutes,
        tracking_code=b.tracking_code,
        special_instructions=b.special_instructions,
        created_at=b.created_at,
        updated_at=b.updated_at,
        confirmed_at=b.confirmed_at,
        started_at=b.started_at,
        completed_at=b.completed_at,
        cancelled_at=b.cancelled_at,
    )


async def _emit_parcel_event(event_type: str, booking_id: str, data: dict) -> None:
    """Emit a parcel delivery event."""
    try:
        from shared.events.kafka_bus import get_event_bus
        from shared.events.base import Event

        bus = get_event_bus()
        event = Event(
            event_type=event_type,
            source_service="booking",
            data={"booking_id": booking_id, **data},
        )
        await bus.publish("parcel.events", event)
    except Exception as exc:
        logger.warning("Failed to emit parcel event", error=str(exc))


@router.post("/parcel", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
async def create_parcel_booking(
    request: ParcelBookingRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create a parcel delivery booking.

    Requirements: 4.1, 4.2, 4.3, 4.4, 4.7
    """
    logger.info("Creating parcel booking", customer_id=request.customer_id)

    # Validate weight limit (also enforced by schema, but double-check)
    if request.parcel_details.weight_kg > 50.0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Parcel weight cannot exceed 50kg",
        )

    distance_km = haversine_distance(
        request.pickup_location.latitude,
        request.pickup_location.longitude,
        request.delivery_location.latitude,
        request.delivery_location.longitude,
    )

    # Use ECONOMY vehicle for parcels by default, price adjusted by size
    price = estimate_price(
        VehicleModel.ECONOMY,
        distance_km,
        parcel_size=request.parcel_details.size.value,
    )

    booking_id = str(uuid.uuid4())
    tracking_code = generate_tracking_code()
    now = datetime.utcnow()

    parcel_data = request.parcel_details.model_dump()
    parcel_data["tracking_code"] = tracking_code

    booking = BookingDB(
        id=booking_id,
        customer_id=request.customer_id,
        status=BookingStatus.PENDING.value,
        trip_type=TripType.PARCEL.value,
        vehicle_model=VehicleModel.ECONOMY.value,
        pickup_location=request.pickup_location.model_dump(),
        dropoff_location=request.delivery_location.model_dump(),
        estimated_price=price,
        estimated_duration_minutes=estimate_arrival_minutes(distance_km, avg_speed_kmh=30),
        parcel_details=parcel_data,
        tracking_code=tracking_code,
        special_instructions=request.special_instructions,
        assignment_timeout_at=now + timedelta(seconds=30),
        created_at=now,
        updated_at=now,
    )
    db.add(booking)

    # Add initial tracking entry
    tracking_entry = ParcelTrackingDB(
        booking_id=booking_id,
        tracking_code=tracking_code,
        status="booked",
        description="Parcel delivery booked",
        timestamp=now,
    )
    db.add(tracking_entry)
    await db.flush()

    await _emit_parcel_event(
        "parcel.booked",
        booking_id,
        {"tracking_code": tracking_code, "status": "booked"},
    )

    await db.commit()
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one()

    logger.info("Parcel booking created", booking_id=booking_id, tracking_code=tracking_code)
    return _booking_to_response(booking)


@router.get("/track/{tracking_code}", response_model=ParcelTrackingResponse)
async def track_parcel(
    tracking_code: str,
    db: AsyncSession = Depends(get_db),
):
    """Get parcel tracking information by tracking code.

    Requirements: 4.4
    """
    result = await db.execute(
        select(ParcelTrackingDB)
        .where(ParcelTrackingDB.tracking_code == tracking_code)
        .order_by(ParcelTrackingDB.timestamp.asc())
    )
    entries = result.scalars().all()

    if not entries:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tracking code not found",
        )

    updates = [
        ParcelTrackingUpdate(
            status=e.status,
            description=e.description,
            photo_url=e.photo_url,
            timestamp=e.timestamp,
        )
        for e in entries
    ]

    return ParcelTrackingResponse(
        tracking_code=tracking_code,
        booking_id=entries[0].booking_id,
        current_status=entries[-1].status,
        updates=updates,
    )


@router.post("/{booking_id}/pickup", response_model=BookingResponse)
async def confirm_pickup(
    booking_id: str,
    request: PickupConfirmRequest,
    db: AsyncSession = Depends(get_db),
):
    """Confirm parcel pickup by driver.

    Requirements: 4.5
    """
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if booking.trip_type != TripType.PARCEL.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pickup confirmation is only for parcel deliveries",
        )

    if BookingStatus(booking.status) not in {BookingStatus.CONFIRMED, BookingStatus.PENDING}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Booking must be confirmed before pickup",
        )

    now = datetime.utcnow()
    booking.driver_id = request.driver_id
    booking.status = BookingStatus.ACTIVE.value
    booking.started_at = now
    booking.updated_at = now

    # Add tracking entry
    tracking = ParcelTrackingDB(
        booking_id=booking_id,
        tracking_code=booking.tracking_code,
        status="picked_up",
        description="Parcel picked up by driver",
        updated_by=request.driver_id,
        timestamp=now,
    )
    db.add(tracking)
    await db.flush()

    await _emit_parcel_event(
        "parcel.picked_up",
        booking_id,
        {
            "tracking_code": booking.tracking_code,
            "driver_id": request.driver_id,
            "recipient_phone": booking.parcel_details.get("recipient_phone") if booking.parcel_details else None,
        },
    )

    await db.commit()
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one()

    logger.info("Parcel pickup confirmed", booking_id=booking_id)
    return _booking_to_response(booking)


@router.post("/{booking_id}/deliver", response_model=BookingResponse)
async def confirm_delivery(
    booking_id: str,
    request: DeliveryConfirmRequest,
    db: AsyncSession = Depends(get_db),
):
    """Confirm parcel delivery with photo proof.

    Requirements: 4.6
    """
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if booking.trip_type != TripType.PARCEL.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivery confirmation is only for parcel deliveries",
        )

    if BookingStatus(booking.status) != BookingStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Booking must be active for delivery confirmation",
        )

    now = datetime.utcnow()
    booking.status = BookingStatus.COMPLETED.value
    booking.completed_at = now
    booking.updated_at = now

    # Update parcel details with delivery photo
    if booking.parcel_details:
        parcel = dict(booking.parcel_details)
        parcel["delivery_photo_url"] = request.photo_proof_url
        booking.parcel_details = parcel

    # Release driver
    if booking.driver_id:
        dr = await db.execute(
            select(DriverLocationDB).where(DriverLocationDB.driver_id == booking.driver_id)
        )
        driver = dr.scalar_one_or_none()
        if driver:
            driver.is_available = True

    # Add tracking entry
    tracking = ParcelTrackingDB(
        booking_id=booking_id,
        tracking_code=booking.tracking_code,
        status="delivered",
        description="Parcel delivered",
        photo_url=request.photo_proof_url,
        updated_by=request.driver_id,
        timestamp=now,
    )
    db.add(tracking)
    await db.flush()

    await _emit_parcel_event(
        "parcel.delivered",
        booking_id,
        {
            "tracking_code": booking.tracking_code,
            "photo_proof_url": request.photo_proof_url,
        },
    )

    await db.commit()
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one()

    logger.info("Parcel delivery confirmed", booking_id=booking_id)
    return _booking_to_response(booking)

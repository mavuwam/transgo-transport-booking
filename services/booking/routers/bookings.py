"""Vehicle booking endpoints.

Requirements: 1.1, 1.2, 1.3, 1.4, 1.5
"""

import uuid
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.enums import BookingStatus, TripType, VehicleModel
from shared.utils.logging import get_logger

from ..booking_utils import (
    estimate_arrival_minutes,
    estimate_price,
    find_nearest_driver,
    haversine_distance,
)
from ..models import BookingDB, DriverLocationDB
from ..schemas import (
    AvailableVehicle,
    AvailableVehiclesResponse,
    BookingCancelRequest,
    BookingResponse,
    BookingStateResponse,
    LocationRequest,
    VehicleBookingRequest,
)

logger = get_logger(__name__)
router = APIRouter()

DRIVER_ASSIGNMENT_TIMEOUT_SECONDS = 30
FALLBACK_TIMEOUT_SECONDS = 120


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


async def _emit_booking_event(
    event_type: str, booking_id: str, data: dict
) -> None:
    """Emit a booking state change event via the event bus."""
    try:
        from shared.events.kafka_bus import get_event_bus
        from shared.events.base import Event

        bus = get_event_bus()
        event = Event(
            event_type=event_type,
            source_service="booking",
            data={"booking_id": booking_id, **data},
        )
        await bus.publish("booking.events", event)
        logger.info("Emitted booking event", event_type=event_type, booking_id=booking_id)
    except Exception as exc:
        logger.warning("Failed to emit booking event", error=str(exc))


async def _try_assign_driver(
    db: AsyncSession,
    booking: BookingDB,
) -> bool:
    """Attempt to assign the nearest available verified driver.

    Returns True if a driver was assigned.
    """
    pickup = booking.pickup_location
    result = await db.execute(
        select(DriverLocationDB).where(
            and_(
                DriverLocationDB.is_available == True,
                DriverLocationDB.is_verified == True,
                DriverLocationDB.vehicle_model == booking.vehicle_model,
            )
        )
    )
    drivers = result.scalars().all()

    driver_tuples = [(d.driver_id, d.latitude, d.longitude) for d in drivers]
    nearest = find_nearest_driver(
        pickup.get("latitude", 0),
        pickup.get("longitude", 0),
        driver_tuples,
    )

    if nearest:
        booking.driver_id = nearest
        booking.status = BookingStatus.CONFIRMED.value
        booking.confirmed_at = datetime.utcnow()
        booking.updated_at = datetime.utcnow()

        # Mark driver as unavailable
        driver_loc = await db.execute(
            select(DriverLocationDB).where(DriverLocationDB.driver_id == nearest)
        )
        driver = driver_loc.scalar_one_or_none()
        if driver:
            driver.is_available = False

        await _emit_booking_event(
            "booking.confirmed",
            booking.id,
            {"driver_id": nearest, "status": BookingStatus.CONFIRMED.value},
        )
        return True
    return False


@router.get("/available-vehicles", response_model=AvailableVehiclesResponse)
async def get_available_vehicles(
    pickup_lat: float,
    pickup_lon: float,
    dropoff_lat: float,
    dropoff_lon: float,
    db: AsyncSession = Depends(get_db),
):
    """Get available vehicle models with pricing and ETA.

    Requirements: 1.1, 1.2
    """
    distance_km = haversine_distance(pickup_lat, pickup_lon, dropoff_lat, dropoff_lon)
    vehicles: list[AvailableVehicle] = []

    for model in VehicleModel:
        result = await db.execute(
            select(DriverLocationDB).where(
                and_(
                    DriverLocationDB.is_available == True,
                    DriverLocationDB.is_verified == True,
                    DriverLocationDB.vehicle_model == model.value,
                )
            )
        )
        available_drivers = result.scalars().all()

        # Calculate ETA from nearest driver
        if available_drivers:
            min_dist = min(
                haversine_distance(pickup_lat, pickup_lon, d.latitude, d.longitude)
                for d in available_drivers
            )
            eta = estimate_arrival_minutes(min_dist)
        else:
            eta = 0

        vehicles.append(
            AvailableVehicle(
                vehicle_model=model,
                estimated_price=estimate_price(model, distance_km),
                estimated_arrival_minutes=eta,
                available_drivers=len(available_drivers),
            )
        )

    return AvailableVehiclesResponse(
        vehicles=vehicles,
        pickup_location=LocationRequest(latitude=pickup_lat, longitude=pickup_lon),
    )


@router.post("/vehicle", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
async def create_vehicle_booking(
    request: VehicleBookingRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create a new vehicle (ride) booking.

    Requirements: 1.1, 1.2, 1.3
    """
    logger.info("Creating vehicle booking", customer_id=request.customer_id)

    distance_km = haversine_distance(
        request.pickup_location.latitude,
        request.pickup_location.longitude,
        request.dropoff_location.latitude,
        request.dropoff_location.longitude,
    )
    price = estimate_price(request.vehicle_model, distance_km)

    booking_id = str(uuid.uuid4())
    now = datetime.utcnow()

    booking = BookingDB(
        id=booking_id,
        customer_id=request.customer_id,
        status=BookingStatus.PENDING.value,
        trip_type=TripType.RIDE.value,
        vehicle_model=request.vehicle_model.value,
        pickup_location=request.pickup_location.model_dump(),
        dropoff_location=request.dropoff_location.model_dump(),
        estimated_price=price,
        estimated_duration_minutes=estimate_arrival_minutes(distance_km, avg_speed_kmh=40),
        special_instructions=request.special_instructions,
        assignment_timeout_at=now + timedelta(seconds=DRIVER_ASSIGNMENT_TIMEOUT_SECONDS),
        created_at=now,
        updated_at=now,
    )
    db.add(booking)
    await db.flush()

    # Attempt immediate driver assignment
    assigned = await _try_assign_driver(db, booking)

    if not assigned:
        logger.info("No driver immediately available", booking_id=booking_id)
        await _emit_booking_event(
            "booking.pending",
            booking_id,
            {"status": BookingStatus.PENDING.value},
        )

    await db.commit()
    # Re-fetch to get updated state
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one()

    logger.info("Vehicle booking created", booking_id=booking_id, status=booking.status)
    return _booking_to_response(booking)


@router.get("/{booking_id}", response_model=BookingResponse)
async def get_booking(
    booking_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get booking details by ID."""
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    return _booking_to_response(booking)


@router.post("/{booking_id}/cancel", response_model=BookingStateResponse)
async def cancel_booking(
    booking_id: str,
    request: BookingCancelRequest,
    db: AsyncSession = Depends(get_db),
):
    """Cancel a booking.

    Requirements: 1.5
    """
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    current = BookingStatus(booking.status)
    if current in {BookingStatus.COMPLETED, BookingStatus.CANCELLED}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel booking in {current.value} state",
        )

    now = datetime.utcnow()
    booking.status = BookingStatus.CANCELLED.value
    booking.cancelled_at = now
    booking.updated_at = now
    booking.cancellation_reason = request.reason

    # Release driver if assigned
    if booking.driver_id:
        dr = await db.execute(
            select(DriverLocationDB).where(DriverLocationDB.driver_id == booking.driver_id)
        )
        driver = dr.scalar_one_or_none()
        if driver:
            driver.is_available = True

    await db.commit()

    await _emit_booking_event(
        "booking.cancelled",
        booking_id,
        {"status": BookingStatus.CANCELLED.value, "reason": request.reason},
    )

    logger.info("Booking cancelled", booking_id=booking_id)
    return BookingStateResponse(
        id=booking_id,
        status=BookingStatus.CANCELLED,
        message="Booking cancelled successfully",
    )


@router.post("/{booking_id}/retry-assignment", response_model=BookingStateResponse)
async def retry_driver_assignment(
    booking_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retry driver assignment for a pending booking (fallback with alternatives).

    Requirements: 1.3, 1.4
    """
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if BookingStatus(booking.status) != BookingStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Can only retry assignment for pending bookings",
        )

    assigned = await _try_assign_driver(db, booking)
    if assigned:
        await db.commit()
        return BookingStateResponse(
            id=booking_id,
            status=BookingStatus.CONFIRMED,
            message="Driver assigned successfully",
        )

    # 2-minute fallback: suggest alternative vehicle models
    pickup = booking.pickup_location
    dropoff = booking.dropoff_location
    distance_km = haversine_distance(
        pickup.get("latitude", 0),
        pickup.get("longitude", 0),
        dropoff.get("latitude", 0),
        dropoff.get("longitude", 0),
    )

    alternatives: list[AvailableVehicle] = []
    for model in VehicleModel:
        if model.value == booking.vehicle_model:
            continue
        dr_result = await db.execute(
            select(DriverLocationDB).where(
                and_(
                    DriverLocationDB.is_available == True,
                    DriverLocationDB.is_verified == True,
                    DriverLocationDB.vehicle_model == model.value,
                )
            )
        )
        avail = dr_result.scalars().all()
        if avail:
            min_dist = min(
                haversine_distance(
                    pickup.get("latitude", 0),
                    pickup.get("longitude", 0),
                    d.latitude,
                    d.longitude,
                )
                for d in avail
            )
            alternatives.append(
                AvailableVehicle(
                    vehicle_model=model,
                    estimated_price=estimate_price(model, distance_km),
                    estimated_arrival_minutes=estimate_arrival_minutes(min_dist),
                    available_drivers=len(avail),
                )
            )

    await _emit_booking_event(
        "booking.assignment_timeout",
        booking_id,
        {"status": BookingStatus.PENDING.value, "alternatives": len(alternatives)},
    )

    return BookingStateResponse(
        id=booking_id,
        status=BookingStatus.PENDING,
        message="No driver available for selected vehicle. See alternative options.",
        alternative_vehicles=alternatives if alternatives else None,
    )


@router.post("/{booking_id}/start", response_model=BookingResponse)
async def start_trip(
    booking_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Mark a confirmed booking as active (trip started).

    Requirements: 1.5
    """
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if BookingStatus(booking.status) != BookingStatus.CONFIRMED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Can only start confirmed bookings",
        )

    now = datetime.utcnow()
    booking.status = BookingStatus.ACTIVE.value
    booking.started_at = now
    booking.updated_at = now
    await db.commit()

    await _emit_booking_event(
        "booking.active", booking_id, {"status": BookingStatus.ACTIVE.value}
    )

    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one()
    return _booking_to_response(booking)


@router.post("/{booking_id}/complete", response_model=BookingResponse)
async def complete_trip(
    booking_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Mark an active booking as completed.

    Requirements: 1.5
    """
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if BookingStatus(booking.status) != BookingStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Can only complete active bookings",
        )

    now = datetime.utcnow()
    booking.status = BookingStatus.COMPLETED.value
    booking.completed_at = now
    booking.updated_at = now

    # Release driver
    if booking.driver_id:
        dr = await db.execute(
            select(DriverLocationDB).where(DriverLocationDB.driver_id == booking.driver_id)
        )
        driver = dr.scalar_one_or_none()
        if driver:
            driver.is_available = True

    await db.commit()

    await _emit_booking_event(
        "booking.completed", booking_id, {"status": BookingStatus.COMPLETED.value}
    )

    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one()
    return _booking_to_response(booking)

"""Location tracking endpoints (Requirement 13.1, 13.7, 13.10)."""

import json
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..map_utils import driver_location_store
from ..models import DriverLocationHistoryDB
from ..schemas import DriverLocationResponse, LocationHistoryResponse, LocationUpdate

router = APIRouter()
logger = get_logger(__name__)


@router.websocket("/ws/driver-location/{driver_id}")
async def websocket_driver_location(websocket: WebSocket, driver_id: str):
    """WebSocket endpoint for real-time driver location updates at 3-second intervals.

    Requirement 13.1: Display Driver's Live_Location with updates every 3 seconds.
    """
    await websocket.accept()
    logger.info("WebSocket connected", driver_id=driver_id)

    try:
        while True:
            data = await websocket.receive_text()
            try:
                update = json.loads(data)
                # Validate the update
                location_update = LocationUpdate(
                    driver_id=driver_id,
                    latitude=update.get("latitude", 0),
                    longitude=update.get("longitude", 0),
                    speed_kmh=update.get("speed_kmh"),
                    heading=update.get("heading"),
                    accuracy_meters=update.get("accuracy_meters"),
                    trip_id=update.get("trip_id"),
                    booking_id=update.get("booking_id"),
                )

                # Store in memory for real-time access
                driver_location_store.update(driver_id, {
                    "latitude": location_update.latitude,
                    "longitude": location_update.longitude,
                    "speed_kmh": location_update.speed_kmh,
                    "heading": location_update.heading,
                    "accuracy_meters": location_update.accuracy_meters,
                    "is_moving": (location_update.speed_kmh or 0) > 1.0,
                    "trip_id": location_update.trip_id,
                    "booking_id": location_update.booking_id,
                })

                # Acknowledge
                await websocket.send_json({
                    "status": "ok",
                    "driver_id": driver_id,
                    "timestamp": datetime.utcnow().isoformat(),
                })

            except (json.JSONDecodeError, ValueError) as e:
                await websocket.send_json({
                    "status": "error",
                    "message": str(e),
                })

    except WebSocketDisconnect:
        driver_location_store.remove(driver_id)
        logger.info("WebSocket disconnected", driver_id=driver_id)


@router.get("/driver-location/{driver_id}", response_model=DriverLocationResponse)
async def get_driver_location(driver_id: str):
    """Get current driver location (Requirement 13.1, 13.7)."""
    location = driver_location_store.get(driver_id)
    if not location:
        raise HTTPException(status_code=404, detail=f"No active location for driver {driver_id}")

    return DriverLocationResponse(
        driver_id=driver_id,
        latitude=location["latitude"],
        longitude=location["longitude"],
        speed_kmh=location.get("speed_kmh"),
        heading=location.get("heading"),
        accuracy_meters=location.get("accuracy_meters"),
        is_moving=location.get("is_moving", True),
        last_updated=location.get("last_updated", datetime.utcnow()),
    )


@router.post("/driver-location/{driver_id}/store")
async def store_location_history(
    driver_id: str,
    update: LocationUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Store driver location to history (Requirement 13.10).

    Used to persist location data for completed trips.
    """
    record = DriverLocationHistoryDB(
        driver_id=driver_id,
        trip_id=update.trip_id,
        booking_id=update.booking_id,
        latitude=update.latitude,
        longitude=update.longitude,
        speed_kmh=update.speed_kmh,
        heading=update.heading,
        accuracy_meters=update.accuracy_meters,
        recorded_at=datetime.utcnow(),
    )
    db.add(record)
    await db.flush()

    # Also update in-memory store
    driver_location_store.update(driver_id, {
        "latitude": update.latitude,
        "longitude": update.longitude,
        "speed_kmh": update.speed_kmh,
        "heading": update.heading,
        "accuracy_meters": update.accuracy_meters,
        "is_moving": (update.speed_kmh or 0) > 1.0,
        "trip_id": update.trip_id,
        "booking_id": update.booking_id,
    })

    return {"status": "stored", "driver_id": driver_id}


@router.get("/location-history/{driver_id}", response_model=LocationHistoryResponse)
async def get_location_history(
    driver_id: str,
    trip_id: str = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    """Get location history for a driver/trip (Requirement 13.10)."""
    query = select(DriverLocationHistoryDB).where(
        DriverLocationHistoryDB.driver_id == driver_id
    )
    if trip_id:
        query = query.where(DriverLocationHistoryDB.trip_id == trip_id)

    query = query.order_by(DriverLocationHistoryDB.recorded_at.desc()).limit(limit)
    result = await db.execute(query)
    records = result.scalars().all()

    points = [
        {
            "latitude": r.latitude,
            "longitude": r.longitude,
            "speed_kmh": r.speed_kmh,
            "heading": r.heading,
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in records
    ]

    return LocationHistoryResponse(
        driver_id=driver_id,
        trip_id=trip_id,
        points=points,
        total_points=len(points),
    )

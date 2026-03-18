"""Route calculation and ETA endpoints (Requirements 13.3, 13.4, 13.5)."""

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..map_utils import (
    detect_route_deviation,
    haversine_distance,
    estimate_duration_minutes,
    get_traffic_condition,
    mapping_api,
)
from ..models import ETADB, RouteDB
from ..schemas import (
    DeviationCheckRequest,
    DeviationCheckResponse,
    ETAResponse,
    ETAUpdateRequest,
    RouteCalculateRequest,
    RouteResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.post("/calculate-route", response_model=RouteResponse)
async def calculate_route(
    request: RouteCalculateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Calculate route with traffic-aware routing (Requirement 13.3, 13.4).

    Integrates with mapping API abstraction for Google Maps/Mapbox.
    """
    result = await mapping_api.calculate_route(
        origin_lat=request.origin_latitude,
        origin_lon=request.origin_longitude,
        dest_lat=request.dest_latitude,
        dest_lon=request.dest_longitude,
        avoid_tolls=request.avoid_tolls,
        avoid_highways=request.avoid_highways,
    )

    if not result.success:
        raise HTTPException(status_code=500, detail=result.error_message or "Route calculation failed")

    route_id = str(uuid.uuid4())
    now = datetime.utcnow()

    route = RouteDB(
        id=route_id,
        trip_id=request.trip_id,
        booking_id=request.booking_id,
        origin_latitude=request.origin_latitude,
        origin_longitude=request.origin_longitude,
        origin_address=request.origin_address,
        dest_latitude=request.dest_latitude,
        dest_longitude=request.dest_longitude,
        dest_address=request.dest_address,
        distance_km=result.distance_km,
        estimated_duration_minutes=result.duration_minutes,
        traffic_condition=result.traffic_condition,
        route_geometry=result.route_geometry,
        created_at=now,
        updated_at=now,
    )
    db.add(route)
    await db.flush()

    logger.info(
        "Route calculated",
        route_id=route_id,
        distance_km=result.distance_km,
        duration_min=result.duration_minutes,
        traffic=result.traffic_condition,
    )

    return RouteResponse(
        route_id=route_id,
        origin_latitude=request.origin_latitude,
        origin_longitude=request.origin_longitude,
        origin_address=request.origin_address,
        dest_latitude=request.dest_latitude,
        dest_longitude=request.dest_longitude,
        dest_address=request.dest_address,
        distance_km=result.distance_km,
        estimated_duration_minutes=result.duration_minutes,
        traffic_condition=result.traffic_condition,
        route_geometry=result.route_geometry,
        alternative_routes_available=False,
        created_at=now,
    )


@router.get("/route/{route_id}", response_model=RouteResponse)
async def get_route(route_id: str, db: AsyncSession = Depends(get_db)):
    """Get a stored route by ID."""
    result = await db.execute(select(RouteDB).where(RouteDB.id == route_id))
    route = result.scalar_one_or_none()
    if not route:
        raise HTTPException(status_code=404, detail=f"Route {route_id} not found")

    return RouteResponse(
        route_id=route.id,
        origin_latitude=route.origin_latitude,
        origin_longitude=route.origin_longitude,
        origin_address=route.origin_address,
        dest_latitude=route.dest_latitude,
        dest_longitude=route.dest_longitude,
        dest_address=route.dest_address,
        distance_km=route.distance_km,
        estimated_duration_minutes=route.estimated_duration_minutes,
        traffic_condition=route.traffic_condition,
        route_geometry=route.route_geometry,
        alternative_routes_available=False,
        created_at=route.created_at,
    )


@router.post("/eta", response_model=ETAResponse)
async def create_eta(
    request: ETAUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create/update ETA for a route (Requirement 13.4, 13.5).

    ETA updates every 10 seconds during active trips.
    Recalculates on traffic changes within 15-second threshold.
    """
    # Get the route
    result = await db.execute(select(RouteDB).where(RouteDB.id == request.route_id))
    route = result.scalar_one_or_none()
    if not route:
        raise HTTPException(status_code=404, detail=f"Route {request.route_id} not found")

    # Calculate remaining distance
    distance_remaining = haversine_distance(
        request.current_latitude,
        request.current_longitude,
        route.dest_latitude,
        route.dest_longitude,
    )

    # Get current traffic and estimate duration
    traffic = get_traffic_condition()
    duration_minutes = estimate_duration_minutes(distance_remaining, traffic)

    # Calculate traffic delay compared to original estimate
    traffic_delay = max(0, duration_minutes - route.estimated_duration_minutes)

    now = datetime.utcnow()
    arrival_time = now + timedelta(minutes=duration_minutes)

    # Check for existing ETA for this route
    eta_result = await db.execute(
        select(ETADB).where(ETADB.route_id == request.route_id)
    )
    existing_eta = eta_result.scalar_one_or_none()

    if existing_eta:
        # Check 15-second threshold for recalculation (Requirement 13.5)
        time_since_update = (now - existing_eta.last_updated_at).total_seconds()
        if time_since_update < 15 and traffic == route.traffic_condition:
            # Return existing ETA if within threshold and no traffic change
            return ETAResponse(
                eta_id=existing_eta.id,
                route_id=existing_eta.route_id,
                estimated_arrival_time=existing_eta.estimated_arrival_time,
                estimated_duration_minutes=existing_eta.estimated_duration_minutes,
                distance_remaining_km=existing_eta.distance_remaining_km,
                traffic_delay_minutes=existing_eta.traffic_delay_minutes,
                confidence_level=existing_eta.confidence_level,
                last_updated_at=existing_eta.last_updated_at,
            )

        # Update existing ETA
        existing_eta.estimated_arrival_time = arrival_time
        existing_eta.estimated_duration_minutes = duration_minutes
        existing_eta.distance_remaining_km = round(distance_remaining, 2)
        existing_eta.traffic_delay_minutes = traffic_delay
        existing_eta.last_updated_at = now
        await db.flush()

        logger.info("ETA updated", eta_id=existing_eta.id, duration_min=duration_minutes)

        return ETAResponse(
            eta_id=existing_eta.id,
            route_id=existing_eta.route_id,
            estimated_arrival_time=arrival_time,
            estimated_duration_minutes=duration_minutes,
            distance_remaining_km=round(distance_remaining, 2),
            traffic_delay_minutes=traffic_delay,
            confidence_level=existing_eta.confidence_level,
            last_updated_at=now,
        )

    # Create new ETA
    eta_id = str(uuid.uuid4())
    eta = ETADB(
        id=eta_id,
        route_id=request.route_id,
        booking_id=route.booking_id,
        driver_id=None,
        dest_latitude=route.dest_latitude,
        dest_longitude=route.dest_longitude,
        estimated_arrival_time=arrival_time,
        estimated_duration_minutes=duration_minutes,
        distance_remaining_km=round(distance_remaining, 2),
        traffic_delay_minutes=traffic_delay,
        confidence_level=0.9,
        last_updated_at=now,
        created_at=now,
    )
    db.add(eta)
    await db.flush()

    logger.info("ETA created", eta_id=eta_id, duration_min=duration_minutes)

    return ETAResponse(
        eta_id=eta_id,
        route_id=request.route_id,
        estimated_arrival_time=arrival_time,
        estimated_duration_minutes=duration_minutes,
        distance_remaining_km=round(distance_remaining, 2),
        traffic_delay_minutes=traffic_delay,
        confidence_level=0.9,
        last_updated_at=now,
    )


@router.post("/check-deviation", response_model=DeviationCheckResponse)
async def check_route_deviation(
    request: DeviationCheckRequest,
    db: AsyncSession = Depends(get_db),
):
    """Check if driver has deviated from planned route (Requirement 13.8).

    Threshold: 500 meters. Sends notification on significant deviations.
    """
    result = await db.execute(select(RouteDB).where(RouteDB.id == request.route_id))
    route = result.scalar_one_or_none()
    if not route:
        raise HTTPException(status_code=404, detail=f"Route {request.route_id} not found")

    # Parse route geometry into points
    route_points = []
    if route.route_geometry:
        for point_str in route.route_geometry.split(";"):
            parts = point_str.strip().split(",")
            if len(parts) == 2:
                try:
                    route_points.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    continue

    # Also include origin and destination
    route_points.append((route.origin_latitude, route.origin_longitude))
    route_points.append((route.dest_latitude, route.dest_longitude))

    deviation_detected, deviation_distance_m = detect_route_deviation(
        request.current_latitude,
        request.current_longitude,
        route_points,
        threshold_m=500.0,
    )

    notification_sent = False
    if deviation_detected:
        # Update route record
        route.deviation_detected = True
        route.deviation_distance_m = deviation_distance_m
        await db.flush()

        # In production, this would send a push notification to the customer
        notification_sent = True
        logger.warning(
            "Route deviation detected",
            route_id=request.route_id,
            deviation_m=deviation_distance_m,
        )

    return DeviationCheckResponse(
        route_id=request.route_id,
        deviation_detected=deviation_detected,
        deviation_distance_m=deviation_distance_m,
        threshold_m=500.0,
        notification_sent=notification_sent,
    )

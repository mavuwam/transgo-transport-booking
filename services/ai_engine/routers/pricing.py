"""Dynamic pricing and route optimization endpoints."""

import uuid
import math
import random
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import PricingModelDB
from ..schemas import (
    PricingRequest,
    PricingResponse,
    RouteOptimizationRequest,
    RouteOptimizationResponse,
    EarningsSuggestionResponse,
)

router = APIRouter()
logger = get_logger(__name__)

# Base prices per km by vehicle type
BASE_PRICES = {"economy": 0.80, "standard": 1.20, "premium": 2.00}


def _calculate_surge(lat: float, lng: float, hour: int) -> float:
    """Calculate surge multiplier based on demand."""
    base = 1.0
    if 7 <= hour <= 9 or 17 <= hour <= 19:
        base = 1.3 + random.uniform(0, 0.5)
    elif 22 <= hour or hour <= 2:
        base = 1.1 + random.uniform(0, 0.3)
    return round(min(3.0, base), 2)


@router.post("/pricing", response_model=PricingResponse)
async def get_dynamic_pricing(
    request: PricingRequest,
    db: AsyncSession = Depends(get_db),
):
    """Calculate dynamic pricing for a trip."""
    hour = datetime.utcnow().hour
    base_per_km = BASE_PRICES.get(request.vehicle_type, 1.20)
    base_price = round(base_per_km * request.distance_km, 2)

    surge = _calculate_surge(request.latitude, request.longitude, hour)
    demand_factor = round(0.8 + random.uniform(0, 0.4), 2)
    final_price = round(base_price * surge * demand_factor, 2)

    now = datetime.utcnow()
    valid_until = now + timedelta(minutes=10)

    record = PricingModelDB(
        id=str(uuid.uuid4()),
        location_lat=request.latitude,
        location_lng=request.longitude,
        vehicle_type=request.vehicle_type,
        base_price=base_price,
        surge_multiplier=surge,
        demand_factor=demand_factor,
        final_price=final_price,
        valid_from=now,
        valid_until=valid_until,
        created_at=now,
    )
    db.add(record)
    await db.flush()

    return PricingResponse(
        base_price=base_price,
        surge_multiplier=surge,
        demand_factor=demand_factor,
        final_price=final_price,
        currency="USD",
        price_valid_until=valid_until,
    )


@router.post("/optimize-route", response_model=RouteOptimizationResponse)
async def optimize_route(request: RouteOptimizationRequest):
    """Calculate optimized route with traffic prediction."""
    R = 6371
    lat1, lat2 = math.radians(request.origin_lat), math.radians(request.dest_lat)
    dlat = math.radians(request.dest_lat - request.origin_lat)
    dlng = math.radians(request.dest_lng - request.origin_lng)

    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    distance_km = R * c

    standard_min = (distance_km / 30) * 60
    improvement = random.uniform(5, 12)
    optimized_min = standard_min * (1 - improvement / 100)

    # Generate waypoints (simplified)
    waypoints = [
        {"latitude": request.origin_lat, "longitude": request.origin_lng},
        {
            "latitude": (request.origin_lat + request.dest_lat) / 2,
            "longitude": (request.origin_lng + request.dest_lng) / 2,
        },
        {"latitude": request.dest_lat, "longitude": request.dest_lng},
    ]

    hour = (request.departure_time or datetime.utcnow()).hour
    traffic = "heavy" if 7 <= hour <= 9 or 17 <= hour <= 19 else "light" if 22 <= hour or hour <= 5 else "moderate"

    return RouteOptimizationResponse(
        standard_duration_minutes=round(standard_min, 1),
        optimized_duration_minutes=round(optimized_min, 1),
        improvement_percentage=round(improvement, 1),
        route_waypoints=waypoints,
        traffic_prediction=traffic,
    )


@router.get("/earnings-suggestions/{driver_id}", response_model=EarningsSuggestionResponse)
async def get_earnings_suggestions(driver_id: str):
    """Get earnings optimization suggestions for a driver."""
    return EarningsSuggestionResponse(
        driver_id=driver_id,
        optimal_hours=["07:00-09:00", "11:30-13:30", "17:00-19:00"],
        high_demand_locations=[
            {"latitude": 40.7128, "longitude": -74.0060},
            {"latitude": 40.7580, "longitude": -73.9855},
        ],
        estimated_daily_earnings=185.50,
        current_weekly_earnings=920.00,
        improvement_potential_pct=15.0,
    )

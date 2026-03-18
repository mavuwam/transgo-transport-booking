"""Demand prediction and trip duration endpoints."""

import uuid
import math
import random
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import DemandPredictionDB
from ..schemas import (
    DemandPredictionRequest,
    DemandPredictionResponse,
    TripDurationRequest,
    TripDurationResponse,
)

router = APIRouter()
logger = get_logger(__name__)

# Simulated demand hotspots (lat, lng, weight)
DEMAND_HOTSPOTS = [
    (40.7128, -74.0060, 0.9),   # NYC
    (34.0522, -118.2437, 0.85),  # LA
    (51.5074, -0.1278, 0.88),   # London
    (48.8566, 2.3522, 0.82),    # Paris
]


def _calculate_demand(lat: float, lng: float, hour: int) -> tuple[float, float]:
    """Calculate predicted demand based on location and time."""
    base_demand = 0.3

    # Proximity to hotspots
    for h_lat, h_lng, weight in DEMAND_HOTSPOTS:
        dist = math.sqrt((lat - h_lat) ** 2 + (lng - h_lng) ** 2)
        if dist < 5.0:
            base_demand += weight * max(0, 1 - dist / 5.0)

    # Time-of-day factor (peak hours: 7-9, 17-19)
    if 7 <= hour <= 9 or 17 <= hour <= 19:
        base_demand *= 1.5
    elif 22 <= hour or hour <= 5:
        base_demand *= 0.6

    demand = min(1.0, base_demand)
    confidence = 0.7 + random.uniform(0, 0.25)
    return round(demand, 3), round(confidence, 3)


@router.post("/predict-demand", response_model=DemandPredictionResponse)
async def predict_demand(
    request: DemandPredictionRequest,
    db: AsyncSession = Depends(get_db),
):
    """Predict ride demand for a location and time window."""
    now = datetime.utcnow()
    window_end = now + timedelta(hours=request.time_window_hours)
    hour = now.hour

    demand, confidence = _calculate_demand(request.latitude, request.longitude, hour)
    surge_active = demand > 0.7

    suggestion = None
    if demand > 0.7:
        suggestion = "High demand area - stay in this zone for optimal pickups"
    elif demand < 0.3:
        suggestion = "Low demand - consider moving to a busier area"

    pred_id = str(uuid.uuid4())
    record = DemandPredictionDB(
        id=pred_id,
        location_lat=request.latitude,
        location_lng=request.longitude,
        predicted_demand=demand,
        confidence=confidence,
        time_window_start=now,
        time_window_end=window_end,
        created_at=now,
    )
    db.add(record)
    await db.flush()

    logger.info("Demand prediction generated", prediction_id=pred_id, demand=demand)

    return DemandPredictionResponse(
        id=pred_id,
        location={"latitude": request.latitude, "longitude": request.longitude},
        predicted_demand=demand,
        confidence=confidence,
        surge_active=surge_active,
        time_window_start=now,
        time_window_end=window_end,
        driver_positioning_suggestion=suggestion,
    )


@router.post("/predict-duration", response_model=TripDurationResponse)
async def predict_trip_duration(request: TripDurationRequest):
    """Predict trip duration using ML model (simulated)."""
    # Haversine-based distance estimation
    R = 6371  # Earth radius in km
    lat1, lat2 = math.radians(request.origin_lat), math.radians(request.dest_lat)
    dlat = math.radians(request.dest_lat - request.origin_lat)
    dlng = math.radians(request.dest_lng - request.origin_lng)

    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    distance_km = R * c

    # Estimate duration: avg speed varies by vehicle type
    speed_map = {"economy": 30, "standard": 35, "premium": 40}
    avg_speed = speed_map.get(request.vehicle_type, 35)

    # Traffic factor based on time
    hour = (request.departure_time or datetime.utcnow()).hour
    traffic_factor = 1.4 if 7 <= hour <= 9 or 17 <= hour <= 19 else 1.0

    predicted_min = (distance_km / avg_speed) * 60 * traffic_factor
    predicted_min = max(3.0, round(predicted_min, 1))

    margin = max(2.0, predicted_min * 0.15)

    factors = ["distance", "vehicle_type"]
    if traffic_factor > 1.0:
        factors.append("peak_hour_traffic")

    return TripDurationResponse(
        predicted_minutes=predicted_min,
        confidence_interval_min=round(predicted_min - margin, 1),
        confidence_interval_max=round(predicted_min + margin, 1),
        accuracy_pct=90.0,
        factors=factors,
    )

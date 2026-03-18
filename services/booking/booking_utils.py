"""Utility functions for the Booking System Service."""

import math
import secrets
import string
from typing import List, Optional, Tuple

from shared.models.enums import VehicleModel


# --- Pricing ---

BASE_PRICES = {
    VehicleModel.ECONOMY: 5.0,
    VehicleModel.STANDARD: 8.0,
    VehicleModel.PREMIUM: 15.0,
}

PER_KM_RATES = {
    VehicleModel.ECONOMY: 1.0,
    VehicleModel.STANDARD: 1.5,
    VehicleModel.PREMIUM: 2.5,
}

PARCEL_SIZE_MULTIPLIERS = {
    "small": 1.0,
    "medium": 1.5,
    "large": 2.0,
}


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two coordinates in km using Haversine formula."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def estimate_price(
    vehicle_model: VehicleModel,
    distance_km: float,
    parcel_size: Optional[str] = None,
) -> float:
    """Estimate price for a booking based on vehicle model and distance."""
    base = BASE_PRICES.get(vehicle_model, 5.0)
    per_km = PER_KM_RATES.get(vehicle_model, 1.0)
    price = base + (per_km * distance_km)
    if parcel_size:
        price *= PARCEL_SIZE_MULTIPLIERS.get(parcel_size, 1.0)
    return round(price, 2)


def estimate_arrival_minutes(distance_km: float, avg_speed_kmh: float = 30.0) -> int:
    """Estimate arrival time in minutes based on distance."""
    if avg_speed_kmh <= 0:
        return 0
    minutes = (distance_km / avg_speed_kmh) * 60
    return max(1, round(minutes))


def generate_tracking_code() -> str:
    """Generate a unique parcel tracking code in format PKG-XXXXXXXX."""
    chars = string.ascii_uppercase + string.digits
    code = "".join(secrets.choice(chars) for _ in range(8))
    return f"PKG-{code}"


def find_nearest_driver(
    pickup_lat: float,
    pickup_lon: float,
    drivers: List[Tuple[str, float, float]],
) -> Optional[str]:
    """Find the nearest available verified driver to the pickup location.

    Args:
        pickup_lat: Pickup latitude
        pickup_lon: Pickup longitude
        drivers: List of (driver_id, latitude, longitude) tuples

    Returns:
        driver_id of nearest driver, or None if no drivers available
    """
    if not drivers:
        return None

    nearest_id = None
    nearest_dist = float("inf")

    for driver_id, lat, lon in drivers:
        dist = haversine_distance(pickup_lat, pickup_lon, lat, lon)
        if dist < nearest_dist:
            nearest_dist = dist
            nearest_id = driver_id

    return nearest_id

"""Map utility functions: distance calculations, route deviation, mapping API abstraction."""

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from math import radians, sin, cos, sqrt, atan2
from typing import Dict, List, Optional, Tuple

from shared.utils.logging import get_logger

logger = get_logger(__name__)


# --- Distance calculations ---

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points using Haversine formula.

    Args:
        lat1, lon1: First point coordinates
        lat2, lon2: Second point coordinates

    Returns:
        Distance in kilometers
    """
    R = 6371.0  # Earth's radius in km
    rlat1, rlon1 = radians(lat1), radians(lon1)
    rlat2, rlon2 = radians(lat2), radians(lon2)
    dlat = rlat2 - rlat1
    dlon = rlon2 - rlon1
    a = sin(dlat / 2) ** 2 + cos(rlat1) * cos(rlat2) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c


def estimate_duration_minutes(distance_km: float, traffic_condition: str = "moderate") -> int:
    """Estimate travel duration based on distance and traffic.

    Args:
        distance_km: Distance in kilometers
        traffic_condition: One of 'light', 'moderate', 'heavy'

    Returns:
        Estimated duration in minutes
    """
    speed_map = {"light": 50.0, "moderate": 35.0, "heavy": 20.0, "unknown": 35.0}
    speed_kmh = speed_map.get(traffic_condition, 35.0)
    if speed_kmh == 0:
        return 0
    return max(1, int((distance_km / speed_kmh) * 60))


def detect_route_deviation(
    current_lat: float,
    current_lon: float,
    route_points: List[Tuple[float, float]],
    threshold_m: float = 500.0,
) -> Tuple[bool, Optional[float]]:
    """Detect if current location deviates from planned route (Requirement 13.8).

    Args:
        current_lat, current_lon: Current position
        route_points: List of (lat, lon) tuples along the route
        threshold_m: Deviation threshold in meters (default 500m)

    Returns:
        Tuple of (deviation_detected, deviation_distance_m)
    """
    if not route_points:
        return False, None

    min_distance_km = float("inf")
    for lat, lon in route_points:
        d = haversine_distance(current_lat, current_lon, lat, lon)
        min_distance_km = min(min_distance_km, d)

    deviation_distance_m = min_distance_km * 1000.0
    return deviation_distance_m > threshold_m, deviation_distance_m


def generate_route_geometry(
    origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float
) -> str:
    """Generate a simplified route geometry string.

    In production, this would come from the mapping API.
    Returns a simple polyline-like representation.
    """
    # Generate intermediate points for a simple route
    steps = 5
    points = []
    for i in range(steps + 1):
        t = i / steps
        lat = origin_lat + t * (dest_lat - origin_lat)
        lon = origin_lon + t * (dest_lon - origin_lon)
        points.append(f"{lat:.6f},{lon:.6f}")
    return ";".join(points)


def get_traffic_condition(hour: Optional[int] = None) -> str:
    """Determine traffic condition based on time of day.

    Args:
        hour: Hour of day (0-23). Uses current hour if None.

    Returns:
        Traffic condition string
    """
    if hour is None:
        hour = datetime.utcnow().hour
    if 7 <= hour <= 9 or 17 <= hour <= 19:
        return "heavy"
    elif 10 <= hour <= 16 or 20 <= hour <= 22:
        return "moderate"
    return "light"


# --- Mapping API Abstraction Layer ---

class MappingAPIResult:
    """Result from a mapping API operation."""

    def __init__(
        self,
        success: bool,
        distance_km: float = 0.0,
        duration_minutes: int = 0,
        route_geometry: Optional[str] = None,
        traffic_condition: str = "moderate",
        error_message: Optional[str] = None,
    ):
        self.success = success
        self.distance_km = distance_km
        self.duration_minutes = duration_minutes
        self.route_geometry = route_geometry
        self.traffic_condition = traffic_condition
        self.error_message = error_message


class GeocodingResult:
    """Result from a geocoding operation."""

    def __init__(
        self,
        success: bool,
        address: Optional[str] = None,
        latitude: float = 0.0,
        longitude: float = 0.0,
        street_name: Optional[str] = None,
        landmark: Optional[str] = None,
        city: Optional[str] = None,
        country: Optional[str] = None,
        error_message: Optional[str] = None,
    ):
        self.success = success
        self.address = address
        self.latitude = latitude
        self.longitude = longitude
        self.street_name = street_name
        self.landmark = landmark
        self.city = city
        self.country = country
        self.error_message = error_message


class MappingAPI(ABC):
    """Abstract mapping API interface (Google Maps/Mapbox abstraction)."""

    @abstractmethod
    async def calculate_route(
        self,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
        avoid_tolls: bool = False,
        avoid_highways: bool = False,
    ) -> MappingAPIResult:
        """Calculate route between two points."""
        ...

    @abstractmethod
    async def geocode(self, address: str) -> List[GeocodingResult]:
        """Forward geocode: address to coordinates."""
        ...

    @abstractmethod
    async def reverse_geocode(self, latitude: float, longitude: float) -> GeocodingResult:
        """Reverse geocode: coordinates to address."""
        ...

    @abstractmethod
    async def search_nearby(
        self, latitude: float, longitude: float, query: str, radius_km: float = 5.0
    ) -> List[GeocodingResult]:
        """Search for places near a location."""
        ...


class DefaultMappingAPI(MappingAPI):
    """Default mapping API implementation (simulated - not actual integration)."""

    # Simulated address database for search/geocoding
    SAMPLE_LOCATIONS = [
        {"address": "123 Main Street", "lat": 40.7128, "lon": -74.0060, "street": "Main Street", "landmark": "City Hall", "city": "New York", "country": "US"},
        {"address": "456 Broadway", "lat": 40.7580, "lon": -73.9855, "street": "Broadway", "landmark": "Times Square", "city": "New York", "country": "US"},
        {"address": "789 Market Street", "lat": 37.7749, "lon": -122.4194, "street": "Market Street", "landmark": "Ferry Building", "city": "San Francisco", "country": "US"},
        {"address": "10 Downing Street", "lat": 51.5034, "lon": -0.1276, "street": "Downing Street", "landmark": "Westminster", "city": "London", "country": "GB"},
        {"address": "1 Champs-Élysées", "lat": 48.8566, "lon": 2.3522, "street": "Champs-Élysées", "landmark": "Arc de Triomphe", "city": "Paris", "country": "FR"},
    ]

    async def calculate_route(
        self,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
        avoid_tolls: bool = False,
        avoid_highways: bool = False,
    ) -> MappingAPIResult:
        """Calculate route with traffic-aware routing."""
        distance_km = haversine_distance(origin_lat, origin_lon, dest_lat, dest_lon)
        # Add 20% for road routing vs straight line
        road_distance = distance_km * 1.2
        traffic = get_traffic_condition()
        duration = estimate_duration_minutes(road_distance, traffic)

        if avoid_highways:
            duration = int(duration * 1.15)
        if avoid_tolls:
            duration = int(duration * 1.05)

        geometry = generate_route_geometry(origin_lat, origin_lon, dest_lat, dest_lon)

        return MappingAPIResult(
            success=True,
            distance_km=round(road_distance, 2),
            duration_minutes=duration,
            route_geometry=geometry,
            traffic_condition=traffic,
        )

    async def geocode(self, address: str) -> List[GeocodingResult]:
        """Forward geocode: search for address."""
        results = []
        query_lower = address.lower()
        for loc in self.SAMPLE_LOCATIONS:
            if query_lower in loc["address"].lower() or query_lower in loc.get("city", "").lower():
                results.append(GeocodingResult(
                    success=True,
                    address=loc["address"],
                    latitude=loc["lat"],
                    longitude=loc["lon"],
                    street_name=loc.get("street"),
                    landmark=loc.get("landmark"),
                    city=loc.get("city"),
                    country=loc.get("country"),
                ))
        if not results:
            # Return a simulated result for any query
            results.append(GeocodingResult(
                success=True,
                address=address,
                latitude=40.7128,
                longitude=-74.0060,
                city="New York",
                country="US",
            ))
        return results

    async def reverse_geocode(self, latitude: float, longitude: float) -> GeocodingResult:
        """Reverse geocode: find address from coordinates."""
        # Find closest sample location
        closest = None
        min_dist = float("inf")
        for loc in self.SAMPLE_LOCATIONS:
            d = haversine_distance(latitude, longitude, loc["lat"], loc["lon"])
            if d < min_dist:
                min_dist = d
                closest = loc

        if closest and min_dist < 50:  # Within 50km
            return GeocodingResult(
                success=True,
                address=closest["address"],
                latitude=latitude,
                longitude=longitude,
                street_name=closest.get("street"),
                landmark=closest.get("landmark"),
                city=closest.get("city"),
                country=closest.get("country"),
            )

        return GeocodingResult(
            success=True,
            address=f"{latitude:.4f}, {longitude:.4f}",
            latitude=latitude,
            longitude=longitude,
        )

    async def search_nearby(
        self, latitude: float, longitude: float, query: str, radius_km: float = 5.0
    ) -> List[GeocodingResult]:
        """Search for places near a location."""
        results = []
        for loc in self.SAMPLE_LOCATIONS:
            d = haversine_distance(latitude, longitude, loc["lat"], loc["lon"])
            if d <= radius_km:
                results.append(GeocodingResult(
                    success=True,
                    address=loc["address"],
                    latitude=loc["lat"],
                    longitude=loc["lon"],
                    street_name=loc.get("street"),
                    landmark=loc.get("landmark"),
                    city=loc.get("city"),
                    country=loc.get("country"),
                ))
        return results


def get_mapping_api(provider: str = "default") -> MappingAPI:
    """Factory to get the appropriate mapping API provider.

    Args:
        provider: Name of the provider ('default', 'google', 'mapbox')

    Returns:
        MappingAPI instance
    """
    providers: Dict[str, type] = {
        "default": DefaultMappingAPI,
    }
    if provider not in providers:
        logger.warning(f"Unknown mapping provider '{provider}', using default")
        return DefaultMappingAPI()
    return providers[provider]()


# --- In-memory driver location store ---

class DriverLocationStore:
    """In-memory store for real-time driver locations."""

    def __init__(self):
        self._locations: Dict[str, dict] = {}

    def update(self, driver_id: str, data: dict) -> None:
        """Update driver location."""
        self._locations[driver_id] = {
            **data,
            "last_updated": datetime.utcnow(),
        }

    def get(self, driver_id: str) -> Optional[dict]:
        """Get current driver location."""
        return self._locations.get(driver_id)

    def remove(self, driver_id: str) -> None:
        """Remove driver from tracking."""
        self._locations.pop(driver_id, None)

    def get_all(self) -> Dict[str, dict]:
        """Get all tracked driver locations."""
        return dict(self._locations)


# Global instances
driver_location_store = DriverLocationStore()
mapping_api = get_mapping_api()


# --- Customer location store ---

class CustomerLocationStore:
    """In-memory store for customer locations."""

    def __init__(self):
        self._locations: Dict[str, dict] = {}

    def update(self, customer_id: str, data: dict) -> None:
        self._locations[customer_id] = {
            **data,
            "last_updated": datetime.utcnow(),
        }

    def get(self, customer_id: str) -> Optional[dict]:
        return self._locations.get(customer_id)


customer_location_store = CustomerLocationStore()

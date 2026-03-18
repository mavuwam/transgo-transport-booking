"""Location, route, and map-related models."""

from datetime import datetime
from typing import Optional, List
from math import radians, sin, cos, sqrt, atan2
from pydantic import Field, field_validator, model_validator
from .base import BaseModel, TimestampMixin


class Coordinates(BaseModel):
    """Geographic coordinates with validation."""

    latitude: float = Field(..., description="Latitude coordinate", ge=-90.0, le=90.0)
    longitude: float = Field(..., description="Longitude coordinate", ge=-180.0, le=180.0)

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, v: float) -> float:
        """Validate latitude is within valid range."""
        if not -90.0 <= v <= 90.0:
            raise ValueError("Latitude must be between -90 and 90 degrees")
        return v

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, v: float) -> float:
        """Validate longitude is within valid range."""
        if not -180.0 <= v <= 180.0:
            raise ValueError("Longitude must be between -180 and 180 degrees")
        return v

    def distance_to(self, other: "Coordinates") -> float:
        """
        Calculate distance to another coordinate using Haversine formula.
        
        Args:
            other: Target coordinates
            
        Returns:
            Distance in kilometers
        """
        # Earth's radius in kilometers
        R = 6371.0
        
        # Convert to radians
        lat1 = radians(self.latitude)
        lon1 = radians(self.longitude)
        lat2 = radians(other.latitude)
        lon2 = radians(other.longitude)
        
        # Haversine formula
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = sin(dlat / 2)**2 + cos(lat1) * cos(lat2) * sin(dlon / 2)**2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        
        distance = R * c
        return distance

    def is_within_radius(self, other: "Coordinates", radius_km: float) -> bool:
        """
        Check if another coordinate is within a given radius.
        
        Args:
            other: Target coordinates
            radius_km: Radius in kilometers
            
        Returns:
            True if within radius, False otherwise
        """
        return self.distance_to(other) <= radius_km


class Location(BaseModel):
    """Enhanced geographic location with coordinates and metadata."""

    coordinates: Coordinates = Field(..., description="Geographic coordinates")
    address: Optional[str] = Field(None, description="Human-readable address")
    landmark: Optional[str] = Field(None, description="Nearby landmark for identification")
    street_name: Optional[str] = Field(None, description="Street name")
    city: Optional[str] = Field(None, description="City name")
    postal_code: Optional[str] = Field(None, description="Postal/ZIP code")
    country: Optional[str] = Field(None, description="Country name")

    @property
    def latitude(self) -> float:
        """Get latitude for convenience."""
        return self.coordinates.latitude

    @property
    def longitude(self) -> float:
        """Get longitude for convenience."""
        return self.coordinates.longitude

    def distance_to(self, other: "Location") -> float:
        """Calculate distance to another location in kilometers."""
        return self.coordinates.distance_to(other.coordinates)

    def is_within_radius(self, other: "Location", radius_km: float) -> bool:
        """Check if another location is within a given radius."""
        return self.coordinates.is_within_radius(other.coordinates, radius_km)


class RoutePoint(BaseModel):
    """A point along a route with timestamp."""

    coordinates: Coordinates = Field(..., description="Geographic coordinates")
    timestamp: datetime = Field(..., description="Time when this point was recorded")
    speed_kmh: Optional[float] = Field(None, description="Speed at this point in km/h", ge=0.0)
    heading: Optional[float] = Field(
        None, description="Heading/bearing in degrees (0-360)", ge=0.0, lt=360.0
    )

    @field_validator("heading")
    @classmethod
    def validate_heading(cls, v: Optional[float]) -> Optional[float]:
        """Validate heading is within valid range."""
        if v is not None and not (0.0 <= v < 360.0):
            raise ValueError("Heading must be between 0 and 360 degrees")
        return v


class Route(TimestampMixin):
    """Route information with path tracking."""

    id: Optional[str] = Field(None, description="Unique route identifier")
    origin: Location = Field(..., description="Starting location")
    destination: Location = Field(..., description="Ending location")
    waypoints: List[RoutePoint] = Field(
        default_factory=list, description="Intermediate points along the route"
    )
    distance_km: float = Field(..., description="Total route distance in kilometers", ge=0.0)
    estimated_duration_minutes: int = Field(
        ..., description="Estimated duration in minutes", ge=0
    )
    actual_duration_minutes: Optional[int] = Field(
        None, description="Actual duration in minutes", ge=0
    )
    traffic_condition: Optional[str] = Field(
        None, description="Current traffic condition (light, moderate, heavy)"
    )
    route_geometry: Optional[str] = Field(
        None, description="Encoded route path (polyline or GeoJSON)"
    )
    alternative_routes_available: bool = Field(
        default=False, description="Whether alternative routes are available"
    )
    deviation_detected: bool = Field(
        default=False, description="Whether route deviation was detected"
    )
    deviation_distance_m: Optional[float] = Field(
        None, description="Distance of deviation in meters", ge=0.0
    )

    @field_validator("traffic_condition")
    @classmethod
    def validate_traffic_condition(cls, v: Optional[str]) -> Optional[str]:
        """Validate traffic condition is a known value."""
        if v is not None:
            valid_conditions = {"light", "moderate", "heavy", "unknown"}
            if v.lower() not in valid_conditions:
                raise ValueError(
                    f"Traffic condition must be one of: {', '.join(valid_conditions)}"
                )
            return v.lower()
        return v

    def calculate_straight_line_distance(self) -> float:
        """Calculate straight-line distance between origin and destination."""
        return self.origin.distance_to(self.destination)

    def add_waypoint(self, point: RoutePoint) -> None:
        """Add a waypoint to the route."""
        self.waypoints.append(point)
        self.update_timestamp()

    def calculate_actual_distance(self) -> float:
        """
        Calculate actual distance traveled based on waypoints.
        
        Returns:
            Total distance in kilometers
        """
        if len(self.waypoints) < 2:
            return 0.0
        
        total_distance = 0.0
        for i in range(len(self.waypoints) - 1):
            total_distance += self.waypoints[i].coordinates.distance_to(
                self.waypoints[i + 1].coordinates
            )
        
        return total_distance

    def detect_deviation(self, current_location: Coordinates, threshold_m: float = 500.0) -> bool:
        """
        Detect if current location deviates from planned route.
        
        Args:
            current_location: Current coordinates
            threshold_m: Deviation threshold in meters
            
        Returns:
            True if deviation detected, False otherwise
        """
        # Simple implementation: check distance to destination
        # In production, this would check against the planned route path
        if not self.waypoints:
            return False
        
        # Find closest waypoint
        min_distance_km = float('inf')
        for waypoint in self.waypoints:
            distance_km = current_location.distance_to(waypoint.coordinates)
            min_distance_km = min(min_distance_km, distance_km)
        
        # Convert threshold to km and check
        threshold_km = threshold_m / 1000.0
        deviation_detected = min_distance_km > threshold_km
        
        if deviation_detected:
            self.deviation_detected = True
            self.deviation_distance_m = min_distance_km * 1000.0
        
        return deviation_detected

    def get_progress_percentage(self) -> float:
        """
        Calculate route progress as percentage.
        
        Returns:
            Progress percentage (0-100)
        """
        if not self.waypoints or self.distance_km == 0:
            return 0.0
        
        traveled = self.calculate_actual_distance()
        return min(100.0, (traveled / self.distance_km) * 100.0)


class ETA(TimestampMixin):
    """Estimated Time of Arrival with dynamic updates."""

    id: Optional[str] = Field(None, description="Unique ETA identifier")
    route_id: Optional[str] = Field(None, description="Associated route ID")
    destination: Location = Field(..., description="Destination location")
    estimated_arrival_time: datetime = Field(..., description="Estimated arrival timestamp")
    estimated_duration_minutes: int = Field(
        ..., description="Estimated duration from now in minutes", ge=0
    )
    distance_remaining_km: float = Field(
        ..., description="Remaining distance in kilometers", ge=0.0
    )
    current_location: Optional[Coordinates] = Field(
        None, description="Current location for ETA calculation"
    )
    traffic_delay_minutes: int = Field(
        default=0, description="Additional delay due to traffic", ge=0
    )
    confidence_level: float = Field(
        default=0.9, description="Confidence level of ETA (0-1)", ge=0.0, le=1.0
    )
    last_updated_at: datetime = Field(
        default_factory=datetime.utcnow, description="Last ETA update timestamp"
    )
    update_count: int = Field(default=0, description="Number of times ETA was updated", ge=0)
    historical_accuracy_minutes: Optional[int] = Field(
        None, description="Historical accuracy margin in minutes"
    )

    @field_validator("confidence_level")
    @classmethod
    def validate_confidence(cls, v: float) -> float:
        """Validate confidence level is between 0 and 1."""
        if not 0.0 <= v <= 1.0:
            raise ValueError("Confidence level must be between 0 and 1")
        return v

    def update_eta(
        self,
        new_arrival_time: datetime,
        new_duration_minutes: int,
        new_distance_km: float,
        traffic_delay: int = 0,
    ) -> None:
        """
        Update ETA with new estimates.
        
        Args:
            new_arrival_time: New estimated arrival time
            new_duration_minutes: New estimated duration
            new_distance_km: New remaining distance
            traffic_delay: Additional traffic delay in minutes
        """
        self.estimated_arrival_time = new_arrival_time
        self.estimated_duration_minutes = new_duration_minutes
        self.distance_remaining_km = new_distance_km
        self.traffic_delay_minutes = traffic_delay
        self.last_updated_at = datetime.utcnow()
        self.update_count += 1
        self.update_timestamp()

    def is_stale(self, max_age_seconds: int = 10) -> bool:
        """
        Check if ETA is stale and needs updating.
        
        Args:
            max_age_seconds: Maximum age in seconds before ETA is considered stale
            
        Returns:
            True if stale, False otherwise
        """
        age = (datetime.utcnow() - self.last_updated_at).total_seconds()
        return age > max_age_seconds

    def calculate_average_speed_kmh(self) -> float:
        """
        Calculate average speed based on remaining distance and time.
        
        Returns:
            Average speed in km/h
        """
        if self.estimated_duration_minutes == 0:
            return 0.0
        
        hours = self.estimated_duration_minutes / 60.0
        return self.distance_remaining_km / hours if hours > 0 else 0.0

    def get_arrival_time_range(self, margin_minutes: int = 5) -> tuple[datetime, datetime]:
        """
        Get arrival time range with margin.
        
        Args:
            margin_minutes: Margin in minutes for the range
            
        Returns:
            Tuple of (earliest, latest) arrival times
        """
        from datetime import timedelta
        
        earliest = self.estimated_arrival_time - timedelta(minutes=margin_minutes)
        latest = self.estimated_arrival_time + timedelta(minutes=margin_minutes)
        
        return (earliest, latest)

    def should_notify_user(self, threshold_minutes: int = 2) -> bool:
        """
        Determine if user should be notified of ETA change.
        
        Args:
            threshold_minutes: Minimum change in minutes to trigger notification
            
        Returns:
            True if notification should be sent
        """
        # This would compare with previous ETA value
        # For now, we check if there's significant traffic delay
        return self.traffic_delay_minutes >= threshold_minutes


class LiveLocation(TimestampMixin):
    """Real-time location tracking for active trips."""

    id: Optional[str] = Field(None, description="Unique tracking identifier")
    driver_id: str = Field(..., description="Driver being tracked")
    trip_id: Optional[str] = Field(None, description="Associated trip ID")
    booking_id: Optional[str] = Field(None, description="Associated booking ID")
    coordinates: Coordinates = Field(..., description="Current coordinates")
    speed_kmh: Optional[float] = Field(None, description="Current speed in km/h", ge=0.0)
    heading: Optional[float] = Field(
        None, description="Current heading in degrees (0-360)", ge=0.0, lt=360.0
    )
    accuracy_meters: Optional[float] = Field(
        None, description="Location accuracy in meters", ge=0.0
    )
    is_moving: bool = Field(default=True, description="Whether vehicle is currently moving")
    last_update_interval_seconds: Optional[int] = Field(
        None, description="Seconds since last update", ge=0
    )

    @field_validator("heading")
    @classmethod
    def validate_heading(cls, v: Optional[float]) -> Optional[float]:
        """Validate heading is within valid range."""
        if v is not None and not (0.0 <= v < 360.0):
            raise ValueError("Heading must be between 0 and 360 degrees")
        return v

    def is_update_overdue(self, expected_interval_seconds: int = 3) -> bool:
        """
        Check if location update is overdue.
        
        Args:
            expected_interval_seconds: Expected update interval
            
        Returns:
            True if update is overdue
        """
        if self.last_update_interval_seconds is None:
            return False
        
        return self.last_update_interval_seconds > expected_interval_seconds * 2

    def distance_from(self, location: Location) -> float:
        """Calculate distance from a location in kilometers."""
        return self.coordinates.distance_to(location.coordinates)

    def update_position(
        self,
        coordinates: Coordinates,
        speed_kmh: Optional[float] = None,
        heading: Optional[float] = None,
        accuracy_meters: Optional[float] = None,
    ) -> None:
        """
        Update current position.
        
        Args:
            coordinates: New coordinates
            speed_kmh: Current speed
            heading: Current heading
            accuracy_meters: Location accuracy
        """
        # Calculate time since last update
        if hasattr(self, 'updated_at'):
            delta = datetime.utcnow() - self.updated_at
            self.last_update_interval_seconds = int(delta.total_seconds())
        
        self.coordinates = coordinates
        self.speed_kmh = speed_kmh
        self.heading = heading
        self.accuracy_meters = accuracy_meters
        
        # Determine if moving based on speed
        if speed_kmh is not None:
            self.is_moving = speed_kmh > 1.0  # Consider moving if speed > 1 km/h
        
        self.update_timestamp()

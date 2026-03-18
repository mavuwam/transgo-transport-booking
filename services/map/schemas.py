"""Pydantic schemas for Map Service."""

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field


# --- Location tracking schemas ---

class LocationUpdate(BaseModel):
    """WebSocket location update from driver."""
    driver_id: str = Field(..., min_length=1)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    speed_kmh: Optional[float] = Field(None, ge=0.0)
    heading: Optional[float] = Field(None, ge=0.0, lt=360.0)
    accuracy_meters: Optional[float] = Field(None, ge=0.0)
    trip_id: Optional[str] = None
    booking_id: Optional[str] = None


class DriverLocationResponse(BaseModel):
    """Current driver location response."""
    driver_id: str
    latitude: float
    longitude: float
    speed_kmh: Optional[float] = None
    heading: Optional[float] = None
    accuracy_meters: Optional[float] = None
    is_moving: bool = True
    last_updated: datetime

    class Config:
        from_attributes = True


class LocationHistoryResponse(BaseModel):
    """Location history for a trip."""
    driver_id: str
    trip_id: Optional[str] = None
    points: List[dict]
    total_points: int


# --- Route calculation schemas ---

class RouteCalculateRequest(BaseModel):
    """Request to calculate a route."""
    origin_latitude: float = Field(..., ge=-90.0, le=90.0)
    origin_longitude: float = Field(..., ge=-180.0, le=180.0)
    dest_latitude: float = Field(..., ge=-90.0, le=90.0)
    dest_longitude: float = Field(..., ge=-180.0, le=180.0)
    origin_address: Optional[str] = None
    dest_address: Optional[str] = None
    trip_id: Optional[str] = None
    booking_id: Optional[str] = None
    avoid_tolls: bool = False
    avoid_highways: bool = False


class RouteResponse(BaseModel):
    """Calculated route response."""
    route_id: str
    origin_latitude: float
    origin_longitude: float
    origin_address: Optional[str] = None
    dest_latitude: float
    dest_longitude: float
    dest_address: Optional[str] = None
    distance_km: float
    estimated_duration_minutes: int
    traffic_condition: Optional[str] = None
    route_geometry: Optional[str] = None
    alternative_routes_available: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class ETAResponse(BaseModel):
    """ETA response."""
    eta_id: str
    route_id: Optional[str] = None
    estimated_arrival_time: datetime
    estimated_duration_minutes: int
    distance_remaining_km: float
    traffic_delay_minutes: int = 0
    confidence_level: float = 0.9
    last_updated_at: datetime

    class Config:
        from_attributes = True


class ETAUpdateRequest(BaseModel):
    """Request to update ETA based on current conditions."""
    route_id: str = Field(..., min_length=1)
    current_latitude: float = Field(..., ge=-90.0, le=90.0)
    current_longitude: float = Field(..., ge=-180.0, le=180.0)
    current_speed_kmh: Optional[float] = Field(None, ge=0.0)


# --- Search schemas ---

class AddressSearchRequest(BaseModel):
    """Address search query parameters."""
    query: str = Field(..., min_length=1, max_length=500)
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0, description="Bias results near this lat")
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0, description="Bias results near this lon")
    limit: int = Field(default=5, ge=1, le=20)


class AddressSearchResult(BaseModel):
    """Single address search result."""
    address: str
    latitude: float
    longitude: float
    landmark: Optional[str] = None
    street_name: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    distance_km: Optional[float] = None


class AddressSearchResponse(BaseModel):
    """Address search response."""
    query: str
    results: List[AddressSearchResult]
    total: int


class AutocompleteResponse(BaseModel):
    """Address autocomplete response."""
    query: str
    suggestions: List[AddressSearchResult]


class DeviationCheckRequest(BaseModel):
    """Request to check route deviation."""
    route_id: str = Field(..., min_length=1)
    current_latitude: float = Field(..., ge=-90.0, le=90.0)
    current_longitude: float = Field(..., ge=-180.0, le=180.0)


class DeviationCheckResponse(BaseModel):
    """Route deviation check result."""
    route_id: str
    deviation_detected: bool
    deviation_distance_m: Optional[float] = None
    threshold_m: float = 500.0
    notification_sent: bool = False


# --- Pickup/Dropoff schemas ---

class PinPlacementRequest(BaseModel):
    """Request to place a pin on the map."""
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    pin_type: str = Field(..., pattern=r"^(pickup|dropoff)$")
    booking_id: Optional[str] = None


class PinPlacementResponse(BaseModel):
    """Pin placement result with resolved address."""
    pin_id: str
    latitude: float
    longitude: float
    pin_type: str
    address: Optional[str] = None
    street_name: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None


class CustomerLocationResponse(BaseModel):
    """Customer's current location display."""
    customer_id: str
    latitude: float
    longitude: float
    address: Optional[str] = None
    accuracy_meters: Optional[float] = None
    last_updated: datetime

"""Pydantic schemas for Trip Manager Service."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# --- Trip recording schemas ---


class LocationSchema(BaseModel):
    """Location data for trip recording."""

    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    address: Optional[str] = None


class VehicleSchema(BaseModel):
    """Vehicle data for trip recording."""

    model: str = Field(..., min_length=1)
    license_plate: Optional[str] = None
    year: Optional[int] = None


class TripRecordRequest(BaseModel):
    """Request to record a completed trip (Requirement 7.1)."""

    booking_id: str = Field(..., min_length=1)
    customer_id: str = Field(..., min_length=1)
    driver_id: str = Field(..., min_length=1)
    trip_type: str = Field(..., pattern=r"^(ride|parcel)$")
    vehicle: VehicleSchema
    pickup_location: LocationSchema
    dropoff_location: LocationSchema
    route_geometry: Optional[str] = Field(None, description="GeoJSON or encoded polyline")
    distance_km: float = Field(..., ge=0.0)
    duration_minutes: int = Field(..., ge=0)
    started_at: datetime
    completed_at: datetime
    base_fare: float = Field(..., ge=0.0)
    distance_fare: float = Field(..., ge=0.0)
    time_fare: float = Field(..., ge=0.0)
    surge_multiplier: float = Field(default=1.0, ge=1.0)
    total_fare: float = Field(..., ge=0.0)
    currency: str = Field(..., pattern=r"^[A-Z]{3}$")
    payment_method: str = Field(..., min_length=1)
    dashcam_footage_available: bool = False
    emergency_activated: bool = False


class TripRecordResponse(BaseModel):
    """Response after recording a trip."""

    id: str
    booking_id: str
    customer_id: str
    driver_id: str
    trip_type: str
    vehicle_model: str
    pickup_address: Optional[str] = None
    dropoff_address: Optional[str] = None
    distance_km: float
    duration_minutes: int
    started_at: datetime
    completed_at: datetime
    total_fare: float
    currency: str
    created_at: datetime

    class Config:
        from_attributes = True


# --- Trip history schemas ---


class TripHistoryResponse(BaseModel):
    """Paginated trip history response (Requirement 7.2)."""

    trips: List[TripRecordResponse]
    total: int
    limit: int
    offset: int


# --- Export schemas ---


class TripExportResponse(BaseModel):
    """Trip export result (Requirement 7.4)."""

    format: str
    data: str
    record_count: int


# --- Spending analytics schemas ---


class MonthlySpending(BaseModel):
    """Monthly spending aggregation."""

    year: int
    month: int
    currency: str
    total_amount: float
    trip_count: int


class YearlySpending(BaseModel):
    """Yearly spending aggregation."""

    year: int
    currency: str
    total_amount: float
    trip_count: int


class SpendingSummaryResponse(BaseModel):
    """Spending summary response (Requirement 7.7)."""

    customer_id: str
    monthly: List[MonthlySpending]
    yearly: List[YearlySpending]
    total_trips: int
    total_spent_by_currency: dict


# --- Retention schemas ---


class RetentionStatusResponse(BaseModel):
    """Retention policy status."""

    trips_checked: int
    trips_deleted: int
    trips_on_legal_hold: int


class LegalHoldRequest(BaseModel):
    """Request to set legal hold on a trip."""

    trip_id: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)

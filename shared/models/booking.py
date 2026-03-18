"""Booking, trip, and vehicle models."""

from datetime import datetime
from typing import Optional
from pydantic import Field, field_validator, model_validator
from .base import BaseModel, TimestampMixin
from .enums import BookingStatus, TripType, VehicleModel, ParcelSize


class Location(BaseModel):
    """Geographic location with coordinates."""

    latitude: float = Field(..., description="Latitude coordinate", ge=-90.0, le=90.0)
    longitude: float = Field(..., description="Longitude coordinate", ge=-180.0, le=180.0)
    address: Optional[str] = Field(None, description="Human-readable address")
    landmark: Optional[str] = Field(None, description="Nearby landmark for identification")


class ParcelDetails(BaseModel):
    """Parcel delivery information."""

    size: ParcelSize = Field(..., description="Parcel size category")
    weight_kg: float = Field(..., description="Parcel weight in kilograms", gt=0.0, le=50.0)
    description: str = Field(..., description="Parcel contents description", min_length=1)
    recipient_name: str = Field(..., description="Recipient name", min_length=1)
    recipient_phone: str = Field(
        ...,
        description="Recipient phone number",
        pattern=r"^\+?[1-9]\d{1,14}$",
    )
    tracking_code: Optional[str] = Field(None, description="Unique tracking code")
    pickup_photo_url: Optional[str] = Field(None, description="Photo proof of pickup")
    delivery_photo_url: Optional[str] = Field(None, description="Photo proof of delivery")

    @field_validator("weight_kg")
    @classmethod
    def validate_weight(cls, v: float) -> float:
        """Ensure parcel weight is within legal limits."""
        if v > 50.0:
            raise ValueError("Parcel weight cannot exceed 50kg")
        return v


class Vehicle(BaseModel):
    """Vehicle information."""

    model_config = {"protected_namespaces": ()}

    model: VehicleModel = Field(..., description="Vehicle category")
    registration_number: str = Field(..., description="Vehicle registration/license plate")
    make: str = Field(..., description="Vehicle manufacturer")
    model_name: str = Field(..., description="Vehicle model name")
    year: int = Field(..., description="Vehicle manufacturing year", ge=1900)
    color: str = Field(..., description="Vehicle color")
    capacity: int = Field(..., description="Passenger capacity", ge=1)

    @field_validator("year")
    @classmethod
    def validate_year(cls, v: int) -> int:
        """Ensure vehicle year is not in the future."""
        current_year = datetime.now().year
        if v > current_year:
            raise ValueError(f"Vehicle year cannot be in the future (max: {current_year})")
        return v


class Booking(TimestampMixin):
    """Booking model with state machine."""

    id: Optional[str] = Field(None, description="Unique booking identifier")
    customer_id: str = Field(..., description="Customer who made the booking")
    driver_id: Optional[str] = Field(None, description="Assigned driver ID")
    status: BookingStatus = Field(
        default=BookingStatus.PENDING,
        description="Current booking status",
    )
    trip_type: TripType = Field(..., description="Type of trip (ride or parcel)")
    vehicle_model: VehicleModel = Field(..., description="Requested vehicle category")
    pickup_location: Location = Field(..., description="Pickup location")
    dropoff_location: Location = Field(..., description="Dropoff location")
    estimated_price: float = Field(..., description="Estimated price in local currency", ge=0.0)
    estimated_arrival_time: Optional[datetime] = Field(
        None, description="Estimated driver arrival time"
    )
    estimated_duration_minutes: Optional[int] = Field(
        None, description="Estimated trip duration", ge=0
    )
    parcel_details: Optional[ParcelDetails] = Field(
        None, description="Parcel information if trip_type is PARCEL"
    )
    special_instructions: Optional[str] = Field(
        None, description="Special instructions from customer"
    )
    assignment_timeout_at: Optional[datetime] = Field(
        None, description="Timestamp when driver assignment times out"
    )
    confirmed_at: Optional[datetime] = Field(None, description="Booking confirmation timestamp")
    started_at: Optional[datetime] = Field(None, description="Trip start timestamp")
    completed_at: Optional[datetime] = Field(None, description="Trip completion timestamp")
    cancelled_at: Optional[datetime] = Field(None, description="Cancellation timestamp")
    cancellation_reason: Optional[str] = Field(None, description="Reason for cancellation")

    @model_validator(mode="after")
    def validate_parcel_details(self) -> "Booking":
        """Ensure parcel details are provided for parcel deliveries."""
        if self.trip_type == TripType.PARCEL and self.parcel_details is None:
            raise ValueError("Parcel details are required for parcel delivery bookings")
        if self.trip_type == TripType.RIDE and self.parcel_details is not None:
            raise ValueError("Parcel details should not be provided for ride bookings")
        return self

    def can_transition_to(self, new_status: BookingStatus) -> bool:
        """Check if transition to new status is valid."""
        valid_transitions = {
            BookingStatus.PENDING: {BookingStatus.CONFIRMED, BookingStatus.CANCELLED},
            BookingStatus.CONFIRMED: {BookingStatus.ACTIVE, BookingStatus.CANCELLED},
            BookingStatus.ACTIVE: {BookingStatus.COMPLETED, BookingStatus.CANCELLED},
            BookingStatus.COMPLETED: set(),  # Terminal state
            BookingStatus.CANCELLED: set(),  # Terminal state
        }
        return new_status in valid_transitions.get(self.status, set())

    def transition_to(self, new_status: BookingStatus, reason: Optional[str] = None) -> None:
        """Transition booking to new status with validation."""
        if not self.can_transition_to(new_status):
            raise ValueError(
                f"Invalid status transition from {self.status} to {new_status}"
            )
        
        self.status = new_status
        self.update_timestamp()
        
        # Update timestamps based on status
        if new_status == BookingStatus.CONFIRMED:
            self.confirmed_at = datetime.utcnow()
        elif new_status == BookingStatus.ACTIVE:
            self.started_at = datetime.utcnow()
        elif new_status == BookingStatus.COMPLETED:
            self.completed_at = datetime.utcnow()
        elif new_status == BookingStatus.CANCELLED:
            self.cancelled_at = datetime.utcnow()
            if reason:
                self.cancellation_reason = reason

    def assign_driver(self, driver_id: str) -> None:
        """Assign a driver to the booking."""
        if self.status != BookingStatus.PENDING:
            raise ValueError("Can only assign driver to pending bookings")
        self.driver_id = driver_id

    def is_active(self) -> bool:
        """Check if booking is currently active."""
        return self.status in {BookingStatus.CONFIRMED, BookingStatus.ACTIVE}

    def is_terminal(self) -> bool:
        """Check if booking is in a terminal state."""
        return self.status in {BookingStatus.COMPLETED, BookingStatus.CANCELLED}


class Trip(TimestampMixin):
    """Completed trip record."""

    id: Optional[str] = Field(None, description="Unique trip identifier")
    booking_id: str = Field(..., description="Associated booking ID")
    customer_id: str = Field(..., description="Customer who booked the trip")
    driver_id: str = Field(..., description="Driver who completed the trip")
    trip_type: TripType = Field(..., description="Type of trip (ride or parcel)")
    vehicle: Vehicle = Field(..., description="Vehicle used for the trip")
    pickup_location: Location = Field(..., description="Actual pickup location")
    dropoff_location: Location = Field(..., description="Actual dropoff location")
    route_geometry: Optional[str] = Field(
        None, description="Route path as GeoJSON or encoded polyline"
    )
    distance_km: float = Field(..., description="Total distance traveled in kilometers", ge=0.0)
    duration_minutes: int = Field(..., description="Actual trip duration in minutes", ge=0)
    started_at: datetime = Field(..., description="Trip start timestamp")
    completed_at: datetime = Field(..., description="Trip completion timestamp")
    base_fare: float = Field(..., description="Base fare amount", ge=0.0)
    distance_fare: float = Field(..., description="Distance-based fare", ge=0.0)
    time_fare: float = Field(..., description="Time-based fare", ge=0.0)
    surge_multiplier: float = Field(default=1.0, description="Surge pricing multiplier", ge=1.0)
    total_fare: float = Field(..., description="Total fare in local currency", ge=0.0)
    currency: str = Field(
        ...,
        description="Currency code (ISO 4217)",
        pattern=r"^[A-Z]{3}$",
    )
    payment_method: str = Field(..., description="Payment method used")
    parcel_details: Optional[ParcelDetails] = Field(
        None, description="Parcel information if trip_type is PARCEL"
    )
    dashcam_footage_available: bool = Field(
        default=False, description="Whether dashcam footage is available"
    )
    emergency_activated: bool = Field(
        default=False, description="Whether emergency button was activated"
    )

    @model_validator(mode="after")
    def validate_trip_data(self) -> "Trip":
        """Validate trip data consistency."""
        # Ensure parcel details match trip type
        if self.trip_type == TripType.PARCEL and self.parcel_details is None:
            raise ValueError("Parcel details are required for parcel delivery trips")
        if self.trip_type == TripType.RIDE and self.parcel_details is not None:
            raise ValueError("Parcel details should not be provided for ride trips")
        
        # Ensure completed_at is after started_at
        if self.completed_at <= self.started_at:
            raise ValueError("Trip completion time must be after start time")
        
        return self

    @field_validator("total_fare")
    @classmethod
    def validate_total_fare(cls, v: float, info) -> float:
        """Validate total fare calculation."""
        # Note: This is a basic check. Actual validation would need access to other fields
        if v < 0:
            raise ValueError("Total fare cannot be negative")
        return v

    def calculate_total_fare(self) -> float:
        """Calculate total fare from components."""
        subtotal = self.base_fare + self.distance_fare + self.time_fare
        return subtotal * self.surge_multiplier

    def get_duration_from_timestamps(self) -> int:
        """Calculate duration in minutes from timestamps."""
        delta = self.completed_at - self.started_at
        return int(delta.total_seconds() / 60)


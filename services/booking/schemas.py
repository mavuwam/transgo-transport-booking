"""Pydantic schemas for Booking System Service."""

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field

from shared.models.enums import BookingStatus, TripType, VehicleModel, ParcelSize


# --- Location schemas ---

class LocationRequest(BaseModel):
    """Location input for booking requests."""
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    address: Optional[str] = None
    landmark: Optional[str] = None


# --- Vehicle booking schemas ---

class VehicleBookingRequest(BaseModel):
    """Request to create a vehicle (ride) booking."""
    customer_id: str = Field(..., min_length=1)
    vehicle_model: VehicleModel
    pickup_location: LocationRequest
    dropoff_location: LocationRequest
    special_instructions: Optional[str] = None


class AvailableVehicle(BaseModel):
    """Available vehicle with pricing and ETA."""
    vehicle_model: VehicleModel
    estimated_price: float = Field(..., ge=0.0)
    estimated_arrival_minutes: int = Field(..., ge=0)
    available_drivers: int = Field(..., ge=0)
    currency: str = "USD"


class AvailableVehiclesResponse(BaseModel):
    """Response listing available vehicles."""
    vehicles: List[AvailableVehicle]
    pickup_location: LocationRequest


class BookingResponse(BaseModel):
    """Booking response model."""
    id: str
    customer_id: str
    driver_id: Optional[str] = None
    status: BookingStatus
    trip_type: TripType
    vehicle_model: VehicleModel
    pickup_location: dict
    dropoff_location: dict
    estimated_price: float
    estimated_arrival_minutes: Optional[int] = None
    tracking_code: Optional[str] = None
    special_instructions: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    confirmed_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# --- Booking state management schemas ---

class BookingCancelRequest(BaseModel):
    """Request to cancel a booking."""
    reason: Optional[str] = None


class BookingStateResponse(BaseModel):
    """Response for booking state transitions."""
    id: str
    status: BookingStatus
    message: str
    alternative_vehicles: Optional[List[AvailableVehicle]] = None


# --- Parcel delivery schemas ---

class ParcelDetailsRequest(BaseModel):
    """Parcel details for delivery booking."""
    size: ParcelSize
    weight_kg: float = Field(..., gt=0.0, le=50.0, description="Weight in kg, max 50")
    description: str = Field(..., min_length=1)
    recipient_name: str = Field(..., min_length=1)
    recipient_phone: str = Field(..., pattern=r"^\+?[1-9]\d{1,14}$")


class ParcelBookingRequest(BaseModel):
    """Request to create a parcel delivery booking."""
    customer_id: str = Field(..., min_length=1)
    pickup_location: LocationRequest
    delivery_location: LocationRequest
    parcel_details: ParcelDetailsRequest
    special_instructions: Optional[str] = None


class ParcelTrackingUpdate(BaseModel):
    """Parcel tracking status update."""
    status: str
    description: Optional[str] = None
    photo_url: Optional[str] = None
    timestamp: datetime


class ParcelTrackingResponse(BaseModel):
    """Parcel tracking information."""
    tracking_code: str
    booking_id: str
    current_status: str
    updates: List[ParcelTrackingUpdate]


class PickupConfirmRequest(BaseModel):
    """Request to confirm parcel pickup."""
    driver_id: str


class DeliveryConfirmRequest(BaseModel):
    """Request to confirm parcel delivery."""
    driver_id: str
    photo_proof_url: str = Field(..., min_length=1)


# --- Communication channel schemas ---

class CommunicationChannelResponse(BaseModel):
    """Communication channel info."""
    id: str
    booking_id: str
    customer_id: str
    driver_id: str
    is_active: bool
    created_at: datetime
    auto_close_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SendMessageRequest(BaseModel):
    """Request to send a message in a channel."""
    sender_id: str
    message_type: str = Field(default="text", pattern=r"^(text|voice_call)$")
    content: str = Field(..., min_length=1)


class MessageResponse(BaseModel):
    """Message response."""
    id: int
    channel_id: str
    sender_id: str
    sender_role: str
    message_type: str
    content: str
    timestamp: datetime

    class Config:
        from_attributes = True

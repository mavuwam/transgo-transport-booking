"""Shared Pydantic data models for type safety across services."""

from shared.models.base import BaseModel, TimestampMixin
from shared.models.enums import (
    VerificationStatus,
    BookingStatus,
    TripType,
    VehicleModel,
    ParcelSize,
    RatingType,
    IncidentStatus,
    LostItemStatus,
    UserRole,
)
from shared.models.user import (
    ContactInformation,
    IdentityDocument,
    VehicleRegistration,
    InsuranceInformation,
    User,
    Customer,
    Driver,
)
from shared.models.booking import (
    Location,
    ParcelDetails,
    Vehicle,
    Booking,
    Trip,
)

__all__ = [
    "BaseModel",
    "TimestampMixin",
    "VerificationStatus",
    "BookingStatus",
    "TripType",
    "VehicleModel",
    "ParcelSize",
    "RatingType",
    "IncidentStatus",
    "LostItemStatus",
    "UserRole",
    "ContactInformation",
    "IdentityDocument",
    "VehicleRegistration",
    "InsuranceInformation",
    "User",
    "Customer",
    "Driver",
    "Location",
    "ParcelDetails",
    "Vehicle",
    "Booking",
    "Trip",
]

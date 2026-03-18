"""Enumerations used across the system."""

from enum import Enum


class VerificationStatus(str, Enum):
    """User verification status."""

    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class BookingStatus(str, Enum):
    """Booking lifecycle status."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TripType(str, Enum):
    """Type of trip."""

    RIDE = "ride"
    PARCEL = "parcel"


class VehicleModel(str, Enum):
    """Available vehicle categories."""

    ECONOMY = "economy"
    STANDARD = "standard"
    PREMIUM = "premium"


class ParcelSize(str, Enum):
    """Parcel size categories."""

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class RatingType(str, Enum):
    """Type of rating."""

    CUSTOMER_TO_DRIVER = "customer_to_driver"
    DRIVER_TO_CUSTOMER = "driver_to_customer"


class IncidentStatus(str, Enum):
    """Dashcam incident status."""

    REPORTED = "reported"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    CLOSED = "closed"


class LostItemStatus(str, Enum):
    """Lost item report status."""

    REPORTED = "reported"
    FOUND = "found"
    IN_TRANSIT = "in_transit"
    RETURNED = "returned"
    NOT_FOUND = "not_found"


class UserRole(str, Enum):
    """User role in the system."""

    CUSTOMER = "customer"
    DRIVER = "driver"
    ADMIN = "admin"

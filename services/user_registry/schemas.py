"""Pydantic schemas for User Registry Service."""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from shared.models.user import (
    ContactInformation,
    IdentityDocument,
    VehicleRegistration,
    InsuranceInformation,
)
from shared.models.enums import VerificationStatus, UserRole


class UserRegistrationRequest(BaseModel):
    """Base user registration request."""

    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    date_of_birth: date
    email: EmailStr
    phone_number: str = Field(..., pattern=r"^\+?[1-9]\d{1,14}$")
    password: str = Field(..., min_length=8, max_length=100)
    government_id: IdentityDocument


class CustomerRegistrationRequest(UserRegistrationRequest):
    """Customer registration request."""

    preferred_currency: Optional[str] = Field(None, pattern=r"^[A-Z]{3}$")
    emergency_contact_name: Optional[str] = Field(None, max_length=200)
    emergency_contact_phone: Optional[str] = Field(None, pattern=r"^\+?[1-9]\d{1,14}$")


class DriverRegistrationRequest(UserRegistrationRequest):
    """Driver registration request."""

    drivers_license: IdentityDocument
    vehicle_registration: VehicleRegistration
    insurance: InsuranceInformation


class UserResponse(BaseModel):
    """User response model."""

    id: str
    role: UserRole
    first_name: str
    last_name: str
    date_of_birth: date
    email: EmailStr
    phone_number: str
    email_verified: bool
    phone_verified: bool
    verification_status: VerificationStatus
    is_active: bool
    created_at: datetime
    updated_at: datetime

    # Customer fields
    preferred_currency: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None

    # Driver fields
    average_rating: Optional[float] = None
    total_trips: Optional[int] = None
    is_available: Optional[bool] = None

    class Config:
        from_attributes = True


class UserUpdateRequest(BaseModel):
    """User profile update request."""

    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    phone_number: Optional[str] = Field(None, pattern=r"^\+?[1-9]\d{1,14}$")
    preferred_currency: Optional[str] = Field(None, pattern=r"^[A-Z]{3}$")
    emergency_contact_name: Optional[str] = Field(None, max_length=200)
    emergency_contact_phone: Optional[str] = Field(None, pattern=r"^\+?[1-9]\d{1,14}$")


class LoginRequest(BaseModel):
    """Login request."""

    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    """Login response."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class TokenData(BaseModel):
    """Token payload data."""

    user_id: str
    role: UserRole
    exp: datetime

"""User and authentication models."""

from datetime import date, datetime
from typing import Optional
from pydantic import EmailStr, Field, field_validator, model_validator
from .base import BaseModel, TimestampMixin
from .enums import VerificationStatus, UserRole


class ContactInformation(BaseModel):
    """Contact information for users."""

    email: EmailStr = Field(..., description="User's email address")
    phone_number: str = Field(
        ...,
        description="User's phone number",
        pattern=r"^\+?[1-9]\d{1,14}$",  # E.164 format
    )
    email_verified: bool = Field(default=False, description="Email verification status")
    phone_verified: bool = Field(default=False, description="Phone verification status")

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, v: str) -> str:
        """Validate phone number format."""
        # Remove spaces and dashes for validation
        cleaned = v.replace(" ", "").replace("-", "")
        if not cleaned.startswith("+"):
            raise ValueError("Phone number must include country code with + prefix")
        return v


class IdentityDocument(BaseModel):
    """Identity document information."""

    document_type: str = Field(
        ...,
        description="Type of document (e.g., 'passport', 'national_id', 'drivers_license')",
    )
    document_number: str = Field(..., description="Document identification number")
    issuing_country: str = Field(
        ...,
        description="ISO 3166-1 alpha-2 country code",
        pattern=r"^[A-Z]{2}$",
    )
    expiry_date: Optional[date] = Field(
        None, description="Document expiry date if applicable"
    )
    document_url: Optional[str] = Field(
        None, description="Secure URL to uploaded document image"
    )

    @field_validator("expiry_date")
    @classmethod
    def validate_expiry_date(cls, v: Optional[date]) -> Optional[date]:
        """Ensure document is not expired."""
        if v and v < date.today():
            raise ValueError("Document has expired")
        return v


class VehicleRegistration(BaseModel):
    """Vehicle registration information for drivers."""

    registration_number: str = Field(..., description="Vehicle registration/license plate")
    vehicle_make: str = Field(..., description="Vehicle manufacturer")
    vehicle_model: str = Field(..., description="Vehicle model")
    vehicle_year: int = Field(..., description="Vehicle manufacturing year", ge=1900)
    vehicle_color: str = Field(..., description="Vehicle color")
    registration_document_url: Optional[str] = Field(
        None, description="URL to registration document"
    )
    expiry_date: Optional[date] = Field(None, description="Registration expiry date")

    @field_validator("vehicle_year")
    @classmethod
    def validate_vehicle_year(cls, v: int) -> int:
        """Ensure vehicle year is not in the future."""
        current_year = datetime.now().year
        if v > current_year:
            raise ValueError(f"Vehicle year cannot be in the future (max: {current_year})")
        return v

    @field_validator("expiry_date")
    @classmethod
    def validate_expiry_date(cls, v: Optional[date]) -> Optional[date]:
        """Ensure registration is not expired."""
        if v and v < date.today():
            raise ValueError("Vehicle registration has expired")
        return v


class InsuranceInformation(BaseModel):
    """Insurance information for drivers."""

    policy_number: str = Field(..., description="Insurance policy number")
    provider: str = Field(..., description="Insurance provider name")
    coverage_type: str = Field(..., description="Type of coverage")
    expiry_date: date = Field(..., description="Insurance expiry date")
    document_url: Optional[str] = Field(None, description="URL to insurance document")

    @field_validator("expiry_date")
    @classmethod
    def validate_expiry_date(cls, v: date) -> date:
        """Ensure insurance is not expired."""
        if v < date.today():
            raise ValueError("Insurance has expired")
        return v


class User(TimestampMixin):
    """Base user model."""

    id: Optional[str] = Field(None, description="Unique user identifier")
    role: UserRole = Field(..., description="User role in the system")
    first_name: str = Field(..., description="User's first name", min_length=1)
    last_name: str = Field(..., description="User's last name", min_length=1)
    date_of_birth: date = Field(..., description="User's date of birth")
    contact_info: ContactInformation = Field(..., description="Contact information")
    government_id: IdentityDocument = Field(..., description="Government-issued ID")
    verification_status: VerificationStatus = Field(
        default=VerificationStatus.PENDING,
        description="User verification status",
    )
    verification_notes: Optional[str] = Field(
        None, description="Notes from verification process"
    )
    is_active: bool = Field(default=True, description="Whether user account is active")

    @field_validator("date_of_birth")
    @classmethod
    def validate_age(cls, v: date) -> date:
        """Validate minimum age requirement (18 years)."""
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 18:
            raise ValueError("User must be at least 18 years old")
        return v

    def can_book_or_accept_trips(self) -> bool:
        """Check if user can book or accept trips."""
        return (
            self.is_active
            and self.verification_status == VerificationStatus.VERIFIED
        )


class Customer(User):
    """Customer user model."""

    role: UserRole = Field(default=UserRole.CUSTOMER, description="User role")
    preferred_currency: Optional[str] = Field(
        None,
        description="Preferred currency code (ISO 4217)",
        pattern=r"^[A-Z]{3}$",
    )
    emergency_contact_name: Optional[str] = Field(
        None, description="Emergency contact name"
    )
    emergency_contact_phone: Optional[str] = Field(
        None, description="Emergency contact phone number"
    )

    @model_validator(mode="after")
    def validate_customer_role(self) -> "Customer":
        """Ensure role is set to CUSTOMER."""
        if self.role != UserRole.CUSTOMER:
            self.role = UserRole.CUSTOMER
        return self


class Driver(User):
    """Driver user model."""

    role: UserRole = Field(default=UserRole.DRIVER, description="User role")
    drivers_license: IdentityDocument = Field(..., description="Driver's license")
    vehicle_registration: VehicleRegistration = Field(
        ..., description="Vehicle registration"
    )
    insurance: InsuranceInformation = Field(..., description="Insurance information")
    average_rating: Optional[float] = Field(
        None, description="Average rating from customers", ge=0.0, le=5.0
    )
    total_trips: int = Field(default=0, description="Total completed trips", ge=0)
    is_available: bool = Field(
        default=False, description="Whether driver is available for trips"
    )
    current_location: Optional[tuple[float, float]] = Field(
        None, description="Current location (latitude, longitude)"
    )

    @field_validator("date_of_birth")
    @classmethod
    def validate_driver_age(cls, v: date) -> date:
        """Validate minimum age requirement for drivers (21 years)."""
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 21:
            raise ValueError("Driver must be at least 21 years old")
        return v

    @model_validator(mode="after")
    def validate_driver_role(self) -> "Driver":
        """Ensure role is set to DRIVER."""
        if self.role != UserRole.DRIVER:
            self.role = UserRole.DRIVER
        return self

    def can_accept_trips(self) -> bool:
        """Check if driver can accept trips."""
        return (
            self.can_book_or_accept_trips()
            and self.is_available
            and self.insurance.expiry_date >= date.today()
        )

    def is_flagged_for_review(self) -> bool:
        """Check if driver should be flagged for review based on ratings."""
        return (
            self.total_trips >= 20
            and self.average_rating is not None
            and self.average_rating < 3.5
        )

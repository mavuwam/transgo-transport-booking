"""Pydantic schemas for Compliance Monitor Service."""

from datetime import datetime
from typing import Optional, List, Dict

from pydantic import BaseModel, Field


# --- Data Deletion ---

class DataDeletionRequest(BaseModel):
    """Request for user data deletion."""
    user_id: str = Field(..., min_length=1)
    reason: str = Field(default="user_request", description="user_request, gdpr, ccpa")


class DataDeletionResponse(BaseModel):
    """Data deletion request response."""
    id: str
    user_id: str
    status: str
    requested_at: datetime
    deadline_at: datetime
    completed_at: Optional[datetime] = None
    preserved_records: Optional[List[str]] = None

    class Config:
        from_attributes = True


# --- Audit Log ---

class AuditLogEntry(BaseModel):
    """Audit log entry."""
    id: str
    user_id: str
    action: str
    resource: str
    accessor_id: str
    jurisdiction: str
    details: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --- Working Hours ---

class WorkingHoursResponse(BaseModel):
    """Driver working hours status."""
    driver_id: str
    date: str
    hours_worked: float
    max_hours_allowed: float
    hours_remaining: float
    is_blocked: bool
    jurisdiction: str


class WorkingHoursUpdateRequest(BaseModel):
    """Update driver working hours."""
    driver_id: str = Field(..., min_length=1)
    hours_to_add: float = Field(..., gt=0)
    jurisdiction: str = Field(default="US")


# --- Insurance ---

class InsuranceCheckResponse(BaseModel):
    """Insurance verification result."""
    driver_id: str
    is_valid: bool
    is_blocked: bool
    expires_at: Optional[datetime] = None
    days_until_expiry: Optional[int] = None
    reminder_sent: bool = False


class InsuranceUpdateRequest(BaseModel):
    """Update driver insurance record."""
    driver_id: str = Field(..., min_length=1)
    policy_number: str = Field(..., min_length=1)
    provider: str = Field(..., min_length=1)
    expires_at: datetime


# --- Jurisdiction ---

class JurisdictionRuleResponse(BaseModel):
    """Jurisdiction compliance rules."""
    jurisdiction: str
    regulation_framework: str
    max_driver_hours: float
    min_customer_age: int
    min_driver_age: int
    service_available: bool
    requires_dashcam_consent: bool
    data_retention_years: int

    class Config:
        from_attributes = True


class ServiceAvailabilityResponse(BaseModel):
    """Service availability check result."""
    jurisdiction: str
    service_available: bool
    reason: Optional[str] = None


# --- Age Verification ---

class AgeVerificationRequest(BaseModel):
    """Age verification request."""
    date_of_birth: str = Field(..., description="YYYY-MM-DD format")
    role: str = Field(..., description="customer or driver")


class AgeVerificationResponse(BaseModel):
    """Age verification result."""
    is_eligible: bool
    age: int
    minimum_age: int
    role: str


# --- Privacy Policy ---

class PrivacyPolicyResponse(BaseModel):
    """Privacy policy content."""
    language: str
    version: str
    content: str
    effective_date: datetime

    class Config:
        from_attributes = True


# --- Regulatory Alert ---

class RegulatoryAlertResponse(BaseModel):
    """Regulatory change alert."""
    jurisdiction: str
    change_description: str
    affected_features: List[str]
    alert_deadline: datetime
    severity: str

"""Pydantic schemas for Verification Service."""

from datetime import datetime
from typing import Optional, Dict, Any

from pydantic import BaseModel, Field

from shared.models.enums import VerificationStatus


class DocumentSubmissionResponse(BaseModel):
    """Response for document submission."""

    document_id: int
    user_id: str
    document_type: str
    status: str
    submitted_at: datetime
    message: str = "Document submitted successfully"

    class Config:
        from_attributes = True


class AutomatedCheckResult(BaseModel):
    """Result of automated document checks."""

    check_name: str
    passed: bool
    details: Optional[str] = None


class VerificationStatusResponse(BaseModel):
    """Verification status response."""

    user_id: str
    overall_status: VerificationStatus
    documents: list[Dict[str, Any]]
    can_accept_trips: bool
    failure_reasons: Optional[list[str]] = None
    last_updated: datetime


class DocumentResubmissionRequest(BaseModel):
    """Request for document resubmission."""

    document_type: str = Field(..., description="Type of document to resubmit")
    reason: Optional[str] = Field(None, description="Reason for resubmission")


class VerificationEventData(BaseModel):
    """Data for verification status change events."""

    user_id: str
    old_status: Optional[VerificationStatus]
    new_status: VerificationStatus
    document_type: Optional[str] = None
    timestamp: datetime
    notes: Optional[str] = None


class DocumentMetadata(BaseModel):
    """Metadata extracted from document."""

    expiry_date: Optional[str] = None
    document_number: Optional[str] = None
    issuing_authority: Optional[str] = None
    additional_info: Optional[Dict[str, Any]] = None

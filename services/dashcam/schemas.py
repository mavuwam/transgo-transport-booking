"""Pydantic schemas for Dashcam Service."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from enum import Enum

from pydantic import BaseModel, Field


class CameraType(str, Enum):
    """Camera type enum."""
    FORWARD = "forward"
    CABIN = "cabin"


class RecordingStatus(str, Enum):
    """Recording session status."""
    PENDING = "pending"
    ACTIVE = "active"
    PAUSED = "paused"
    STOPPED = "stopped"
    FAILED = "failed"


class HealthStatus(str, Enum):
    """Device health status."""
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"


class IncidentType(str, Enum):
    """Incident type enum."""
    SAFETY = "safety"
    DISPUTE = "dispute"
    ACCIDENT = "accident"
    EMERGENCY = "emergency"
    OTHER = "other"


# --- Session Schemas ---

class ActivateRecordingRequest(BaseModel):
    """Request to activate dashcam recording."""
    trip_id: str = Field(..., description="Trip identifier")
    driver_id: str = Field(..., description="Driver identifier")
    cameras: List[CameraType] = Field(
        default=[CameraType.FORWARD, CameraType.CABIN],
        description="Camera streams to activate",
    )
    resolution: str = Field(default="720p", description="Minimum recording resolution")

    class Config:
        from_attributes = True


class ActivateRecordingResponse(BaseModel):
    """Response for recording activation."""
    session_id: str
    trip_id: str
    driver_id: str
    status: RecordingStatus
    forward_camera_active: bool
    cabin_camera_active: bool
    resolution: str
    websocket_url: str
    started_at: datetime
    message: str = "Recording session activated"

    class Config:
        from_attributes = True


class SessionStatusResponse(BaseModel):
    """Recording session status response."""
    session_id: str
    trip_id: str
    driver_id: str
    status: RecordingStatus
    forward_camera_active: bool
    cabin_camera_active: bool
    resolution: str
    health_status: str
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class StopRecordingResponse(BaseModel):
    """Response for stopping a recording."""
    session_id: str
    status: RecordingStatus
    ended_at: datetime
    message: str = "Recording session stopped"


# --- Footage Schemas ---

class FootageResponse(BaseModel):
    """Footage record response."""
    footage_id: str
    session_id: str
    trip_id: str
    camera_type: str
    storage_provider: str
    file_size_bytes: Optional[int] = None
    duration_seconds: Optional[float] = None
    resolution: str
    encrypted: bool
    retention_days: int
    incident_flagged: bool
    recorded_at: datetime

    class Config:
        from_attributes = True


class FootageListResponse(BaseModel):
    """List of footage records for a trip."""
    trip_id: str
    footage: List[FootageResponse]
    total_count: int
    access_granted: bool
    incident_reference: Optional[str] = None


# --- Incident Schemas ---

class FlagIncidentRequest(BaseModel):
    """Request to flag an incident."""
    trip_id: str = Field(..., description="Trip identifier")
    incident_type: IncidentType = Field(..., description="Type of incident")
    reported_by: str = Field(..., description="User ID of reporter")
    description: Optional[str] = Field(None, description="Incident description")

    class Config:
        from_attributes = True


class FlagIncidentResponse(BaseModel):
    """Response for incident flagging."""
    incident_id: str
    trip_id: str
    incident_type: str
    status: str
    retention_extended_to_days: int
    reported_at: datetime
    message: str = "Incident flagged and footage retention extended to 90 days"

    class Config:
        from_attributes = True


class IncidentStatusResponse(BaseModel):
    """Incident status response."""
    incident_id: str
    trip_id: str
    incident_type: str
    status: str
    description: Optional[str] = None
    reported_by: str
    reported_at: datetime
    resolved_at: Optional[datetime] = None


# --- Health & Failure Schemas ---

class HealthCheckRequest(BaseModel):
    """Health check report from dashcam device."""
    session_id: str = Field(..., description="Recording session ID")
    camera_type: CameraType = Field(..., description="Camera being checked")
    status: HealthStatus = Field(..., description="Current health status")
    details: Optional[Dict[str, Any]] = None


class HealthCheckResponse(BaseModel):
    """Health check response."""
    session_id: str
    health_status: str
    last_check: datetime
    message: str


class RecordingFailureNotification(BaseModel):
    """Notification about recording failure."""
    session_id: str
    driver_id: str
    trip_id: str
    failure_type: str
    error_message: Optional[str] = None
    driver_notified: bool
    occurred_at: datetime


# --- Privacy Schemas ---

class ConsentRequest(BaseModel):
    """Request to record consent."""
    user_id: str = Field(..., description="User identifier")
    jurisdiction: str = Field(..., description="Jurisdiction code (e.g., EU, US-CA)")
    consent_type: str = Field(..., description="Type of consent (recording, cabin_recording)")
    consented: bool = Field(..., description="Whether consent is given")


class ConsentResponse(BaseModel):
    """Consent record response."""
    user_id: str
    jurisdiction: str
    consent_type: str
    consented: bool
    consented_at: Optional[datetime] = None
    message: str


class JurisdictionRulesResponse(BaseModel):
    """Recording rules for a jurisdiction."""
    jurisdiction: str
    recording_allowed: bool
    cabin_recording_allowed: bool
    consent_required: bool
    consent_type: str  # explicit / implicit / not_required
    data_retention_max_days: Optional[int] = None
    notes: str

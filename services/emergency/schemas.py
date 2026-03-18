"""Pydantic schemas for Emergency Service."""

from datetime import datetime
from typing import Optional, List, Dict

from pydantic import BaseModel, Field


class EmergencyActivateRequest(BaseModel):
    """Request to activate emergency response."""
    trip_id: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    driver_id: str = Field(..., min_length=1)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    emergency_type: str = Field(default="general", description="general, accident, medical, threat")


class EmergencyIncidentResponse(BaseModel):
    """Emergency incident response."""
    id: str
    trip_id: str
    user_id: str
    driver_id: str
    status: str
    latitude: float
    longitude: float
    emergency_type: str
    emergency_services_notified: bool
    safety_team_notified_at: Optional[datetime] = None
    emergency_services_notified_at: Optional[datetime] = None
    dashcam_footage_flagged: bool
    communication_logs_preserved: bool
    trip_data_preserved: bool
    emergency_contacts_shared: bool
    resolution_notes: Optional[str] = None
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[str] = None
    activated_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class EmergencyResolveRequest(BaseModel):
    """Request to resolve an emergency."""
    resolved_by: str = Field(..., min_length=1, description="Authority or team member resolving")
    resolution_notes: str = Field(..., min_length=5, max_length=2000)


class LocationUpdateRequest(BaseModel):
    """Location update during emergency tracking."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class EmergencyReportResponse(BaseModel):
    """Generated emergency incident report."""
    incident_id: str
    trip_id: str
    user_id: str
    driver_id: str
    emergency_type: str
    activated_at: datetime
    resolved_at: Optional[datetime]
    duration_minutes: Optional[float]
    location: Dict[str, float]
    actions_taken: List[str]
    data_preserved: Dict[str, bool]

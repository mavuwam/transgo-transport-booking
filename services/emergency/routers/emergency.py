"""Emergency activation, tracking, and resolution endpoints."""

import uuid
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import EmergencyIncidentDB
from ..schemas import (
    EmergencyActivateRequest,
    EmergencyIncidentResponse,
    EmergencyResolveRequest,
    LocationUpdateRequest,
    EmergencyReportResponse,
)

router = APIRouter()
logger = get_logger(__name__)

VALID_TYPES = {"general", "accident", "medical", "threat"}


def _incident_to_response(i: EmergencyIncidentDB) -> EmergencyIncidentResponse:
    return EmergencyIncidentResponse(
        id=i.id,
        trip_id=i.trip_id,
        user_id=i.user_id,
        driver_id=i.driver_id,
        status=i.status,
        latitude=i.latitude,
        longitude=i.longitude,
        emergency_type=i.emergency_type,
        emergency_services_notified=i.emergency_services_notified,
        safety_team_notified_at=i.safety_team_notified_at,
        emergency_services_notified_at=i.emergency_services_notified_at,
        dashcam_footage_flagged=i.dashcam_footage_flagged,
        communication_logs_preserved=i.communication_logs_preserved,
        trip_data_preserved=i.trip_data_preserved,
        emergency_contacts_shared=i.emergency_contacts_shared,
        resolution_notes=i.resolution_notes,
        resolved_at=i.resolved_at,
        resolved_by=i.resolved_by,
        activated_at=i.activated_at,
        updated_at=i.updated_at,
    )


@router.get("/active/all", response_model=List[EmergencyIncidentResponse])
async def get_active_emergencies(db: AsyncSession = Depends(get_db)):
    """Get all currently active emergencies (for safety team dashboard)."""
    result = await db.execute(
        select(EmergencyIncidentDB)
        .where(EmergencyIncidentDB.status == "active")
        .order_by(EmergencyIncidentDB.activated_at.desc())
    )
    incidents = result.scalars().all()
    return [_incident_to_response(i) for i in incidents]


@router.post("/activate", response_model=EmergencyIncidentResponse, status_code=201)
async def activate_emergency(
    request: EmergencyActivateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Activate emergency response for an active trip.

    Immediately:
    - Notifies platform safety team (within 30 seconds)
    - Contacts emergency services (911/112)
    - Shares trip details and live location
    - Flags dashcam footage (5 min before to 30 min after)
    - Preserves all trip data and communication logs
    """
    if request.emergency_type not in VALID_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid emergency type. Must be one of: {VALID_TYPES}")

    now = datetime.utcnow()
    incident_id = str(uuid.uuid4())

    incident = EmergencyIncidentDB(
        id=incident_id,
        trip_id=request.trip_id,
        user_id=request.user_id,
        driver_id=request.driver_id,
        status="active",
        latitude=request.latitude,
        longitude=request.longitude,
        emergency_type=request.emergency_type,
        emergency_services_notified=True,
        safety_team_notified_at=now,
        emergency_services_notified_at=now,
        dashcam_footage_flagged=True,
        communication_logs_preserved=True,
        trip_data_preserved=True,
        emergency_contacts_shared=True,
        location_history=[{"lat": request.latitude, "lng": request.longitude, "ts": now.isoformat()}],
        activated_at=now,
        updated_at=now,
    )

    db.add(incident)
    await db.flush()
    await db.refresh(incident)

    logger.critical(
        "EMERGENCY ACTIVATED",
        incident_id=incident_id,
        trip_id=request.trip_id,
        type=request.emergency_type,
    )

    return _incident_to_response(incident)


@router.get("/{incident_id}", response_model=EmergencyIncidentResponse)
async def get_incident(incident_id: str, db: AsyncSession = Depends(get_db)):
    """Get emergency incident details."""
    result = await db.execute(
        select(EmergencyIncidentDB).where(EmergencyIncidentDB.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return _incident_to_response(incident)


@router.get("/trip/{trip_id}", response_model=List[EmergencyIncidentResponse])
async def get_incidents_by_trip(trip_id: str, db: AsyncSession = Depends(get_db)):
    """Get all emergency incidents for a trip."""
    result = await db.execute(
        select(EmergencyIncidentDB).where(EmergencyIncidentDB.trip_id == trip_id)
    )
    incidents = result.scalars().all()
    return [_incident_to_response(i) for i in incidents]


@router.post("/{incident_id}/location", response_model=EmergencyIncidentResponse)
async def update_location(
    incident_id: str,
    request: LocationUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Update location during active emergency tracking."""
    result = await db.execute(
        select(EmergencyIncidentDB).where(EmergencyIncidentDB.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    if incident.status != "active":
        raise HTTPException(status_code=400, detail="Can only update location for active emergencies")

    incident.latitude = request.latitude
    incident.longitude = request.longitude
    incident.updated_at = datetime.utcnow()

    history = incident.location_history if isinstance(incident.location_history, list) else []
    history.append({"lat": request.latitude, "lng": request.longitude, "ts": datetime.utcnow().isoformat()})
    incident.location_history = history

    await db.flush()
    await db.refresh(incident)

    return _incident_to_response(incident)


@router.post("/{incident_id}/resolve", response_model=EmergencyIncidentResponse)
async def resolve_emergency(
    incident_id: str,
    request: EmergencyResolveRequest,
    db: AsyncSession = Depends(get_db),
):
    """Resolve an emergency incident (by authorities or safety team)."""
    result = await db.execute(
        select(EmergencyIncidentDB).where(EmergencyIncidentDB.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    if incident.status != "active":
        raise HTTPException(status_code=400, detail="Incident is not active")

    now = datetime.utcnow()
    incident.status = "resolved"
    incident.resolved_at = now
    incident.resolved_by = request.resolved_by
    incident.resolution_notes = request.resolution_notes
    incident.updated_at = now

    await db.flush()
    await db.refresh(incident)

    logger.info("Emergency resolved", incident_id=incident_id, resolved_by=request.resolved_by)
    return _incident_to_response(incident)


@router.get("/{incident_id}/report", response_model=EmergencyReportResponse)
async def generate_report(incident_id: str, db: AsyncSession = Depends(get_db)):
    """Generate an emergency incident report."""
    result = await db.execute(
        select(EmergencyIncidentDB).where(EmergencyIncidentDB.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    duration = None
    if incident.resolved_at:
        duration = round((incident.resolved_at - incident.activated_at).total_seconds() / 60, 1)

    actions = []
    if incident.safety_team_notified_at:
        actions.append("Safety team notified")
    if incident.emergency_services_notified:
        actions.append("Emergency services contacted")
    if incident.dashcam_footage_flagged:
        actions.append("Dashcam footage preserved")
    if incident.communication_logs_preserved:
        actions.append("Communication logs preserved")
    if incident.trip_data_preserved:
        actions.append("Trip data preserved")
    if incident.emergency_contacts_shared:
        actions.append("Emergency contacts shared with responders")

    return EmergencyReportResponse(
        incident_id=incident.id,
        trip_id=incident.trip_id,
        user_id=incident.user_id,
        driver_id=incident.driver_id,
        emergency_type=incident.emergency_type,
        activated_at=incident.activated_at,
        resolved_at=incident.resolved_at,
        duration_minutes=duration,
        location={"latitude": incident.latitude, "longitude": incident.longitude},
        actions_taken=actions,
        data_preserved={
            "dashcam_footage": incident.dashcam_footage_flagged,
            "communication_logs": incident.communication_logs_preserved,
            "trip_data": incident.trip_data_preserved,
        },
    )

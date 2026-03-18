"""Incident management endpoints for Dashcam Service."""

from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.events.base import Event
from shared.events.kafka_bus import get_event_bus
from shared.utils.logging import get_logger

from ..models import IncidentReportDB, FootageRecordDB
from ..schemas import (
    FlagIncidentRequest,
    FlagIncidentResponse,
    IncidentStatusResponse,
    IncidentType,
)

logger = get_logger(__name__)
router = APIRouter()

INCIDENT_RETENTION_DAYS = 90


@router.post(
    "/flag-incident",
    response_model=FlagIncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def flag_incident(
    request: FlagIncidentRequest,
    db: AsyncSession = Depends(get_db),
) -> FlagIncidentResponse:
    """Flag a safety incident and extend footage retention to 90 days.

    Creates an incident report and extends the retention period of all
    footage associated with the trip from 30 days to 90 days.
    """
    logger.info("Incident flagged", trip_id=request.trip_id, incident_type=request.incident_type.value)

    incident_id = str(uuid4())
    now = datetime.utcnow()

    # Create incident report
    incident = IncidentReportDB(
        incident_id=incident_id,
        trip_id=request.trip_id,
        reported_by=request.reported_by,
        incident_type=request.incident_type.value,
        description=request.description,
        status="reported",
        original_retention_days=30,
        extended_retention_days=INCIDENT_RETENTION_DAYS,
    )
    db.add(incident)

    # Extend retention on all footage for this trip
    new_retention_expires = now + timedelta(days=INCIDENT_RETENTION_DAYS)
    stmt = (
        update(FootageRecordDB)
        .where(FootageRecordDB.trip_id == request.trip_id)
        .values(
            incident_flagged=True,
            retention_days=INCIDENT_RETENTION_DAYS,
            retention_expires_at=new_retention_expires,
            updated_at=now,
        )
    )
    await db.execute(stmt)

    # Link footage to incident
    footage_stmt = select(FootageRecordDB).where(FootageRecordDB.trip_id == request.trip_id)
    footage_result = await db.execute(footage_stmt)
    footage_records = footage_result.scalars().all()

    if footage_records:
        incident.footage_id = footage_records[0].footage_id

    await db.commit()

    # Emit event
    try:
        event_bus = get_event_bus()
        event = Event(
            event_type="dashcam.incident_flagged",
            source_service="dashcam",
            data={
                "incident_id": incident_id,
                "trip_id": request.trip_id,
                "incident_type": request.incident_type.value,
                "retention_extended_to": INCIDENT_RETENTION_DAYS,
            },
        )
        await event_bus.publish("dashcam.events", event)
    except Exception as e:
        logger.warning("Failed to publish incident event", error=str(e))

    logger.info(
        "Incident created and footage retention extended",
        incident_id=incident_id,
        trip_id=request.trip_id,
        retention_days=INCIDENT_RETENTION_DAYS,
    )

    return FlagIncidentResponse(
        incident_id=incident_id,
        trip_id=request.trip_id,
        incident_type=request.incident_type.value,
        status="reported",
        retention_extended_to_days=INCIDENT_RETENTION_DAYS,
        reported_at=now,
    )


@router.get("/incidents/{incident_id}", response_model=IncidentStatusResponse)
async def get_incident_status(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> IncidentStatusResponse:
    """Get incident report status."""
    stmt = select(IncidentReportDB).where(IncidentReportDB.incident_id == incident_id)
    result = await db.execute(stmt)
    incident = result.scalar_one_or_none()

    if not incident:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

    return IncidentStatusResponse(
        incident_id=incident.incident_id,
        trip_id=incident.trip_id,
        incident_type=incident.incident_type,
        status=incident.status,
        description=incident.description,
        reported_by=incident.reported_by,
        reported_at=incident.reported_at,
        resolved_at=incident.resolved_at,
    )


@router.get("/incidents/trip/{trip_id}")
async def get_trip_incidents(
    trip_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get all incidents for a trip."""
    stmt = select(IncidentReportDB).where(IncidentReportDB.trip_id == trip_id)
    result = await db.execute(stmt)
    incidents = result.scalars().all()

    return [
        {
            "incident_id": i.incident_id,
            "trip_id": i.trip_id,
            "incident_type": i.incident_type,
            "status": i.status,
            "description": i.description,
            "reported_by": i.reported_by,
            "reported_at": i.reported_at,
            "resolved_at": i.resolved_at,
        }
        for i in incidents
    ]

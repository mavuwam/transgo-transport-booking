"""Footage storage and retrieval endpoints for Dashcam Service."""

from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import FootageRecordDB, FootageAccessLogDB, IncidentReportDB
from ..schemas import FootageListResponse, FootageResponse
from ..storage import FootageEncryption, get_storage_backend

logger = get_logger(__name__)
router = APIRouter()

DEFAULT_RETENTION_DAYS = 30
INCIDENT_RETENTION_DAYS = 90


@router.get("/footage/{trip_id}", response_model=FootageListResponse)
async def get_trip_footage(
    trip_id: str,
    incident_id: Optional[str] = None,
    accessed_by: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
) -> FootageListResponse:
    """Retrieve footage records for a trip.

    Requires a valid incident report reference for access.
    All access attempts are audit-logged.
    """
    if not accessed_by:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="accessed_by parameter is required for audit logging",
        )

    # Check if there's a valid incident report for this trip
    has_incident = False
    if incident_id:
        stmt = select(IncidentReportDB).where(
            IncidentReportDB.incident_id == incident_id,
            IncidentReportDB.trip_id == trip_id,
        )
        result = await db.execute(stmt)
        incident = result.scalar_one_or_none()
        has_incident = incident is not None

    # Authorized access requires valid incident reference
    access_granted = has_incident

    # Get footage records
    stmt = select(FootageRecordDB).where(FootageRecordDB.trip_id == trip_id)
    result = await db.execute(stmt)
    footage_records = result.scalars().all()

    # Log access attempt
    for record in footage_records:
        access_log = FootageAccessLogDB(
            footage_id=record.footage_id,
            trip_id=trip_id,
            accessed_by=accessed_by,
            access_type="view",
            incident_id=incident_id,
            access_granted=access_granted,
            denial_reason=None if access_granted else "No valid incident reference provided",
        )
        db.add(access_log)

    await db.commit()

    if not access_granted:
        logger.warning(
            "Footage access denied",
            trip_id=trip_id,
            accessed_by=accessed_by,
            incident_id=incident_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Valid incident report reference required to access footage.",
        )

    footage_list = [
        FootageResponse(
            footage_id=r.footage_id,
            session_id=r.session_id,
            trip_id=r.trip_id,
            camera_type=r.camera_type,
            storage_provider=r.storage_provider,
            file_size_bytes=r.file_size_bytes,
            duration_seconds=r.duration_seconds,
            resolution=r.resolution,
            encrypted=r.encrypted,
            retention_days=r.retention_days,
            incident_flagged=r.incident_flagged,
            recorded_at=r.recorded_at,
        )
        for r in footage_records
    ]

    logger.info("Footage accessed", trip_id=trip_id, accessed_by=accessed_by, count=len(footage_list))

    return FootageListResponse(
        trip_id=trip_id,
        footage=footage_list,
        total_count=len(footage_list),
        access_granted=True,
        incident_reference=incident_id,
    )


@router.post("/footage/store")
async def store_footage(
    session_id: str,
    trip_id: str,
    driver_id: str,
    camera_type: str,
    resolution: str = "720p",
    duration_seconds: Optional[float] = None,
    trip_metadata: Optional[dict] = None,
    db: AsyncSession = Depends(get_db),
):
    """Store a footage record with encryption.

    Creates a footage record with 30-day default retention and
    encrypts the storage reference.
    """
    footage_id = str(uuid4())
    now = datetime.utcnow()
    retention_expires = now + timedelta(days=DEFAULT_RETENTION_DAYS)

    # Generate encryption key
    encryption_key_id = FootageEncryption.generate_key_id(trip_id, camera_type)

    # Build storage path
    date_prefix = now.strftime("%Y/%m/%d")
    storage_path = f"footage/{date_prefix}/{trip_id}/{camera_type}/{footage_id}"

    footage_record = FootageRecordDB(
        footage_id=footage_id,
        session_id=session_id,
        trip_id=trip_id,
        driver_id=driver_id,
        camera_type=camera_type,
        storage_path=storage_path,
        storage_provider="s3",
        duration_seconds=duration_seconds,
        resolution=resolution,
        encrypted=True,
        encryption_key_id=encryption_key_id,
        retention_days=DEFAULT_RETENTION_DAYS,
        retention_expires_at=retention_expires,
        trip_metadata=trip_metadata,
        recorded_at=now,
    )
    db.add(footage_record)
    await db.commit()
    await db.refresh(footage_record)

    logger.info("Footage record stored", footage_id=footage_id, trip_id=trip_id, camera_type=camera_type)

    return {
        "footage_id": footage_id,
        "storage_path": storage_path,
        "encryption_key_id": encryption_key_id,
        "retention_days": DEFAULT_RETENTION_DAYS,
        "retention_expires_at": retention_expires.isoformat(),
    }


@router.delete("/footage/expired")
async def cleanup_expired_footage(
    db: AsyncSession = Depends(get_db),
):
    """Clean up footage that has exceeded its retention period.

    Deletes footage records where retention has expired and
    the footage is not flagged for an incident.
    """
    now = datetime.utcnow()

    stmt = select(FootageRecordDB).where(
        and_(
            FootageRecordDB.retention_expires_at <= now,
            FootageRecordDB.incident_flagged == False,
        )
    )
    result = await db.execute(stmt)
    expired_records = result.scalars().all()

    deleted_count = 0
    storage = get_storage_backend("s3")

    for record in expired_records:
        try:
            await storage.delete(record.storage_path)
            await db.delete(record)
            deleted_count += 1
        except Exception as e:
            logger.error("Failed to delete expired footage", footage_id=record.footage_id, error=str(e))

    await db.commit()

    logger.info("Expired footage cleanup completed", deleted_count=deleted_count)

    return {
        "deleted_count": deleted_count,
        "checked_at": now.isoformat(),
    }

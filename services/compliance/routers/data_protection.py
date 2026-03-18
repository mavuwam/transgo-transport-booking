"""Data protection, deletion requests, and audit logging endpoints."""

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import DataDeletionRequestDB, AuditLogDB
from ..schemas import DataDeletionRequest, DataDeletionResponse, AuditLogEntry

router = APIRouter()
logger = get_logger(__name__)

DELETION_TIMELINE_DAYS = 30
AUDIT_RETENTION_YEARS = 3


@router.post("/delete-request", response_model=DataDeletionResponse, status_code=201)
async def create_deletion_request(
    request: DataDeletionRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create a user data deletion request (GDPR/CCPA compliance)."""
    # Check for existing pending request
    existing = await db.execute(
        select(DataDeletionRequestDB).where(
            DataDeletionRequestDB.user_id == request.user_id,
            DataDeletionRequestDB.status == "pending",
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Pending deletion request already exists for this user")

    now = datetime.utcnow()
    req_id = str(uuid.uuid4())

    deletion = DataDeletionRequestDB(
        id=req_id,
        user_id=request.user_id,
        status="pending",
        requested_at=now,
        deadline_at=now + timedelta(days=DELETION_TIMELINE_DAYS),
        preserved_records=["transaction_records", "legal_holds"],
        audit_trail=[{"action": "request_created", "timestamp": now.isoformat(), "reason": request.reason}],
        created_at=now,
    )

    db.add(deletion)
    await db.flush()
    await db.refresh(deletion)

    logger.info("Data deletion request created", request_id=req_id, user_id=request.user_id)

    return DataDeletionResponse(
        id=deletion.id,
        user_id=deletion.user_id,
        status=deletion.status,
        requested_at=deletion.requested_at,
        deadline_at=deletion.deadline_at,
        preserved_records=deletion.preserved_records if isinstance(deletion.preserved_records, list) else [],
    )


@router.get("/delete-request/{request_id}", response_model=DataDeletionResponse)
async def get_deletion_request(request_id: str, db: AsyncSession = Depends(get_db)):
    """Get deletion request status."""
    result = await db.execute(
        select(DataDeletionRequestDB).where(DataDeletionRequestDB.id == request_id)
    )
    deletion = result.scalar_one_or_none()
    if not deletion:
        raise HTTPException(status_code=404, detail="Deletion request not found")

    return DataDeletionResponse(
        id=deletion.id,
        user_id=deletion.user_id,
        status=deletion.status,
        requested_at=deletion.requested_at,
        deadline_at=deletion.deadline_at,
        completed_at=deletion.completed_at,
        preserved_records=deletion.preserved_records if isinstance(deletion.preserved_records, list) else [],
    )


@router.post("/delete-request/{request_id}/process", response_model=DataDeletionResponse)
async def process_deletion(request_id: str, db: AsyncSession = Depends(get_db)):
    """Process a pending deletion request (admin action)."""
    result = await db.execute(
        select(DataDeletionRequestDB).where(DataDeletionRequestDB.id == request_id)
    )
    deletion = result.scalar_one_or_none()
    if not deletion:
        raise HTTPException(status_code=404, detail="Deletion request not found")

    if deletion.status != "pending":
        raise HTTPException(status_code=400, detail="Request is not in pending status")

    now = datetime.utcnow()
    deletion.status = "completed"
    deletion.completed_at = now

    trail = deletion.audit_trail if isinstance(deletion.audit_trail, list) else []
    trail.append({"action": "deletion_completed", "timestamp": now.isoformat()})
    deletion.audit_trail = trail

    await db.flush()
    await db.refresh(deletion)

    logger.info("Data deletion completed", request_id=request_id, user_id=deletion.user_id)

    return DataDeletionResponse(
        id=deletion.id,
        user_id=deletion.user_id,
        status=deletion.status,
        requested_at=deletion.requested_at,
        deadline_at=deletion.deadline_at,
        completed_at=deletion.completed_at,
        preserved_records=deletion.preserved_records if isinstance(deletion.preserved_records, list) else [],
    )


@router.post("/audit-log", response_model=AuditLogEntry, status_code=201)
async def create_audit_log(
    user_id: str,
    action: str,
    resource: str,
    accessor_id: str,
    jurisdiction: str = "US",
    details: str = None,
    db: AsyncSession = Depends(get_db),
):
    """Create an audit log entry for data access."""
    log_id = str(uuid.uuid4())
    now = datetime.utcnow()

    log = AuditLogDB(
        id=log_id,
        user_id=user_id,
        action=action,
        resource=resource,
        accessor_id=accessor_id,
        jurisdiction=jurisdiction,
        details=details,
        created_at=now,
    )
    db.add(log)
    await db.flush()

    return AuditLogEntry(
        id=log.id,
        user_id=log.user_id,
        action=log.action,
        resource=log.resource,
        accessor_id=log.accessor_id,
        jurisdiction=log.jurisdiction,
        details=log.details,
        created_at=log.created_at,
    )


@router.get("/audit-log/{user_id}")
async def get_audit_logs(
    user_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """Get audit logs for a user."""
    stmt = (
        select(AuditLogDB)
        .where(AuditLogDB.user_id == user_id)
        .order_by(AuditLogDB.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(stmt)
    logs = result.scalars().all()

    return {
        "user_id": user_id,
        "logs": [
            AuditLogEntry(
                id=l.id, user_id=l.user_id, action=l.action, resource=l.resource,
                accessor_id=l.accessor_id, jurisdiction=l.jurisdiction,
                details=l.details, created_at=l.created_at,
            )
            for l in logs
        ],
        "page": page,
        "page_size": page_size,
    }

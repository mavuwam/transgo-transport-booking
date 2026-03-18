"""Verification workflow endpoints."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.events.base import Event
from shared.events.kafka_bus import get_event_bus
from shared.models.enums import VerificationStatus
from shared.utils.logging import get_logger

from ..models import VerificationDocumentDB, VerificationQueueDB, VerificationHistoryDB

logger = get_logger(__name__)
router = APIRouter()


class VerificationDecisionRequest(BaseModel):
    """Request for verification decision."""

    document_id: int
    decision: str  # "approve" or "reject"
    notes: Optional[str] = None
    reviewer_id: str


class QueueItemResponse(BaseModel):
    """Response for queue item."""

    queue_id: int
    user_id: str
    document_id: int
    document_type: str
    status: str
    priority: int
    requires_manual_review: bool
    automated_checks: dict
    submitted_at: datetime


@router.get("/queue", response_model=list[QueueItemResponse])
async def get_verification_queue(
    status_filter: Optional[str] = "queued",
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """Get verification queue items.

    Args:
        status_filter: Filter by status (queued, processing, completed)
        limit: Maximum number of items to return
        db: Database session

    Returns:
        List of queue items
    """
    # Build query
    stmt = (
        select(VerificationQueueDB, VerificationDocumentDB)
        .join(
            VerificationDocumentDB,
            VerificationQueueDB.document_id == VerificationDocumentDB.id,
        )
        .order_by(
            VerificationQueueDB.priority.desc(),
            VerificationQueueDB.created_at.asc(),
        )
        .limit(limit)
    )

    if status_filter:
        stmt = stmt.where(VerificationQueueDB.status == status_filter)

    result = await db.execute(stmt)
    items = result.all()

    return [
        QueueItemResponse(
            queue_id=queue.id,
            user_id=queue.user_id,
            document_id=queue.document_id,
            document_type=doc.document_type,
            status=queue.status,
            priority=queue.priority,
            requires_manual_review=doc.requires_manual_review,
            automated_checks=doc.automated_checks or {},
            submitted_at=doc.submitted_at,
        )
        for queue, doc in items
    ]


@router.post("/queue/{queue_id}/process")
async def start_processing(
    queue_id: int,
    reviewer_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Start processing a queue item.

    Args:
        queue_id: Queue item ID
        reviewer_id: ID of reviewer starting processing
        db: Database session

    Returns:
        Updated queue item
    """
    # Get queue item
    stmt = select(VerificationQueueDB).where(VerificationQueueDB.id == queue_id)
    result = await db.execute(stmt)
    queue_item = result.scalar_one_or_none()

    if not queue_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Queue item not found",
        )

    if queue_item.status != "queued":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Queue item is already {queue_item.status}",
        )

    # Update queue item
    queue_item.status = "processing"
    queue_item.assigned_to = reviewer_id
    queue_item.processing_started_at = datetime.utcnow()
    queue_item.updated_at = datetime.utcnow()

    await db.commit()

    logger.info(
        "Started processing queue item",
        queue_id=queue_id,
        reviewer_id=reviewer_id,
    )

    return {"message": "Processing started", "queue_id": queue_id}


@router.post("/review")
async def review_document(
    request: VerificationDecisionRequest,
    db: AsyncSession = Depends(get_db),
):
    """Review and approve/reject a document.

    Args:
        request: Verification decision request
        db: Database session

    Returns:
        Review result
    """
    if request.decision not in {"approve", "reject"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decision must be 'approve' or 'reject'",
        )

    # Get document
    stmt = select(VerificationDocumentDB).where(
        VerificationDocumentDB.id == request.document_id
    )
    result = await db.execute(stmt)
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    old_status = document.verification_status

    # Update document
    if request.decision == "approve":
        document.verification_status = "approved"
    else:
        document.verification_status = "rejected"

    document.verification_notes = request.notes
    document.verified_by = request.reviewer_id
    document.verified_at = datetime.utcnow()
    document.updated_at = datetime.utcnow()

    # Update queue item
    stmt = select(VerificationQueueDB).where(
        VerificationQueueDB.document_id == request.document_id,
        VerificationQueueDB.status == "processing",
    )
    result = await db.execute(stmt)
    queue_item = result.scalar_one_or_none()

    if queue_item:
        queue_item.status = "completed"
        queue_item.processing_completed_at = datetime.utcnow()
        queue_item.updated_at = datetime.utcnow()

    # Add to history
    history_entry = VerificationHistoryDB(
        user_id=document.user_id,
        document_id=document.id,
        event_type="document_reviewed",
        old_status=old_status,
        new_status=document.verification_status,
        notes=request.notes,
        performed_by=request.reviewer_id,
    )
    db.add(history_entry)

    await db.commit()

    logger.info(
        "Document reviewed",
        document_id=request.document_id,
        decision=request.decision,
        reviewer_id=request.reviewer_id,
    )

    # Check if user's overall verification status should be updated
    await _update_user_verification_status(document.user_id, db)

    # Emit event
    try:
        event_bus = get_event_bus()
        event = Event(
            event_type="verification.status_changed",
            source_service="verification",
            data={
                "user_id": document.user_id,
                "document_id": document.id,
                "document_type": document.document_type,
                "old_status": old_status,
                "new_status": document.verification_status,
                "notes": request.notes,
            },
        )
        await event_bus.publish("verification.events", event)
    except Exception as e:
        logger.warning("Failed to publish event", error=str(e))

    return {
        "message": f"Document {request.decision}d successfully",
        "document_id": request.document_id,
        "status": document.verification_status,
    }


@router.post("/auto-approve/{document_id}")
async def auto_approve_document(
    document_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Automatically approve a document that passed all automated checks.

    Args:
        document_id: Document ID
        db: Database session

    Returns:
        Approval result
    """
    # Get document
    stmt = select(VerificationDocumentDB).where(
        VerificationDocumentDB.id == document_id
    )
    result = await db.execute(stmt)
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    if document.requires_manual_review:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document requires manual review",
        )

    # Check if all automated checks passed
    automated_checks = document.automated_checks or {}
    checks = automated_checks.get("checks", [])
    all_passed = all(check.get("passed", False) for check in checks)

    if not all_passed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not all automated checks passed",
        )

    old_status = document.verification_status

    # Auto-approve
    document.verification_status = "approved"
    document.verification_notes = "Automatically approved - all checks passed"
    document.verified_by = "system"
    document.verified_at = datetime.utcnow()
    document.updated_at = datetime.utcnow()

    # Update queue item
    stmt = select(VerificationQueueDB).where(
        VerificationQueueDB.document_id == document_id,
        VerificationQueueDB.status.in_(["queued", "processing"]),
    )
    result = await db.execute(stmt)
    queue_item = result.scalar_one_or_none()

    if queue_item:
        queue_item.status = "completed"
        queue_item.processing_completed_at = datetime.utcnow()
        queue_item.updated_at = datetime.utcnow()

    # Add to history
    history_entry = VerificationHistoryDB(
        user_id=document.user_id,
        document_id=document.id,
        event_type="document_auto_approved",
        old_status=old_status,
        new_status="approved",
        notes="Automatically approved - all checks passed",
        performed_by="system",
    )
    db.add(history_entry)

    await db.commit()

    logger.info("Document auto-approved", document_id=document_id)

    # Update user verification status
    await _update_user_verification_status(document.user_id, db)

    # Emit event
    try:
        event_bus = get_event_bus()
        event = Event(
            event_type="verification.status_changed",
            source_service="verification",
            data={
                "user_id": document.user_id,
                "document_id": document.id,
                "document_type": document.document_type,
                "old_status": old_status,
                "new_status": "approved",
                "notes": "Automatically approved",
            },
        )
        await event_bus.publish("verification.events", event)
    except Exception as e:
        logger.warning("Failed to publish event", error=str(e))

    return {
        "message": "Document auto-approved successfully",
        "document_id": document_id,
        "status": "approved",
    }


async def _update_user_verification_status(
    user_id: str,
    db: AsyncSession,
) -> None:
    """Update user's overall verification status based on documents.

    Args:
        user_id: User ID
        db: Database session
    """
    # Get all documents for user
    stmt = select(VerificationDocumentDB).where(
        VerificationDocumentDB.user_id == user_id
    )
    result = await db.execute(stmt)
    documents = result.scalars().all()

    if not documents:
        return

    # Determine overall status
    statuses = [doc.verification_status for doc in documents]

    if any(status == "rejected" for status in statuses):
        overall_status = VerificationStatus.REJECTED
    elif all(status == "approved" for status in statuses):
        overall_status = VerificationStatus.VERIFIED
    else:
        overall_status = VerificationStatus.PENDING

    # Emit user verification status change event
    try:
        event_bus = get_event_bus()
        event = Event(
            event_type="verification.user_status_changed",
            source_service="verification",
            data={
                "user_id": user_id,
                "verification_status": overall_status.value,
                "document_count": len(documents),
            },
        )
        await event_bus.publish("verification.events", event)
    except Exception as e:
        logger.warning("Failed to publish user status event", error=str(e))

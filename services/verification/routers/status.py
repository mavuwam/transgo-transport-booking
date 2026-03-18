"""Verification status endpoints."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.enums import VerificationStatus
from shared.utils.logging import get_logger

from ..models import VerificationDocumentDB, VerificationHistoryDB
from ..schemas import VerificationStatusResponse

logger = get_logger(__name__)
router = APIRouter()


class ResubmissionRequest(BaseModel):
    """Request for document resubmission."""

    document_type: str
    reason: Optional[str] = None


@router.get("/status/{user_id}", response_model=VerificationStatusResponse)
async def get_verification_status(
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get verification status for a user.

    Args:
        user_id: User identifier
        db: Database session

    Returns:
        Verification status response

    Raises:
        HTTPException: If user not found
    """
    # Get all documents for user
    stmt = select(VerificationDocumentDB).where(
        VerificationDocumentDB.user_id == user_id
    )
    result = await db.execute(stmt)
    documents = result.scalars().all()

    if not documents:
        # No documents submitted yet
        return VerificationStatusResponse(
            user_id=user_id,
            overall_status=VerificationStatus.PENDING,
            documents=[],
            can_accept_trips=False,
            failure_reasons=None,
            last_updated=datetime.utcnow(),
        )

    # Build document list
    doc_list = []
    failure_reasons = []

    for doc in documents:
        doc_info = {
            "document_id": doc.id,
            "document_type": doc.document_type,
            "status": doc.verification_status,
            "submitted_at": doc.submitted_at.isoformat(),
            "verified_at": doc.verified_at.isoformat() if doc.verified_at else None,
            "requires_manual_review": doc.requires_manual_review,
        }

        if doc.verification_status == "rejected" and doc.verification_notes:
            doc_info["rejection_reason"] = doc.verification_notes
            failure_reasons.append(
                f"{doc.document_type}: {doc.verification_notes}"
            )

        doc_list.append(doc_info)

    # Determine overall status
    statuses = [doc.verification_status for doc in documents]

    if any(status == "rejected" for status in statuses):
        overall_status = VerificationStatus.REJECTED
    elif all(status == "approved" for status in statuses):
        overall_status = VerificationStatus.VERIFIED
    else:
        overall_status = VerificationStatus.PENDING

    # Determine if user can accept trips
    can_accept_trips = overall_status == VerificationStatus.VERIFIED

    # Get last updated timestamp
    last_updated = max(doc.updated_at for doc in documents)

    logger.info(
        "Retrieved verification status",
        user_id=user_id,
        overall_status=overall_status.value,
        document_count=len(documents),
    )

    return VerificationStatusResponse(
        user_id=user_id,
        overall_status=overall_status,
        documents=doc_list,
        can_accept_trips=can_accept_trips,
        failure_reasons=failure_reasons if failure_reasons else None,
        last_updated=last_updated,
    )


@router.post("/resubmit/{user_id}")
async def request_resubmission(
    user_id: str,
    request: ResubmissionRequest,
    db: AsyncSession = Depends(get_db),
):
    """Request resubmission for a rejected document.

    Args:
        user_id: User identifier
        request: Resubmission request
        db: Database session

    Returns:
        Resubmission instructions

    Raises:
        HTTPException: If document not found or not rejected
    """
    # Get document
    stmt = select(VerificationDocumentDB).where(
        VerificationDocumentDB.user_id == user_id,
        VerificationDocumentDB.document_type == request.document_type,
    )
    result = await db.execute(stmt)
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No {request.document_type} document found for user",
        )

    if document.verification_status != "rejected":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document is not rejected (current status: {document.verification_status})",
        )

    # Add to history
    history_entry = VerificationHistoryDB(
        user_id=user_id,
        document_id=document.id,
        event_type="resubmission_requested",
        old_status=document.verification_status,
        new_status="pending_resubmission",
        notes=request.reason or "User requested resubmission",
    )
    db.add(history_entry)

    await db.commit()

    logger.info(
        "Resubmission requested",
        user_id=user_id,
        document_type=request.document_type,
    )

    return {
        "message": "Resubmission request recorded",
        "document_type": request.document_type,
        "rejection_reason": document.verification_notes,
        "instructions": (
            "Please submit a new document using the POST /verification/documents endpoint. "
            "Make sure to address the rejection reason provided."
        ),
    }


@router.get("/history/{user_id}")
async def get_verification_history(
    user_id: str,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """Get verification history for a user.

    Args:
        user_id: User identifier
        limit: Maximum number of history entries to return
        db: Database session

    Returns:
        List of verification history entries
    """
    stmt = (
        select(VerificationHistoryDB)
        .where(VerificationHistoryDB.user_id == user_id)
        .order_by(VerificationHistoryDB.timestamp.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    history = result.scalars().all()

    return [
        {
            "id": entry.id,
            "event_type": entry.event_type,
            "old_status": entry.old_status,
            "new_status": entry.new_status,
            "notes": entry.notes,
            "performed_by": entry.performed_by,
            "timestamp": entry.timestamp.isoformat(),
            "metadata": entry.metadata,
        }
        for entry in history
    ]


@router.get("/stats")
async def get_verification_stats(
    db: AsyncSession = Depends(get_db),
):
    """Get verification statistics.

    Args:
        db: Database session

    Returns:
        Verification statistics
    """
    # Get all documents
    stmt = select(VerificationDocumentDB)
    result = await db.execute(stmt)
    documents = result.scalars().all()

    # Calculate stats
    total_documents = len(documents)
    pending = sum(1 for doc in documents if doc.verification_status == "pending")
    approved = sum(1 for doc in documents if doc.verification_status == "approved")
    rejected = sum(1 for doc in documents if doc.verification_status == "rejected")
    requires_manual_review = sum(1 for doc in documents if doc.requires_manual_review)

    # Get unique users
    unique_users = len(set(doc.user_id for doc in documents))

    return {
        "total_documents": total_documents,
        "unique_users": unique_users,
        "pending": pending,
        "approved": approved,
        "rejected": rejected,
        "requires_manual_review": requires_manual_review,
        "approval_rate": (approved / total_documents * 100) if total_documents > 0 else 0,
    }

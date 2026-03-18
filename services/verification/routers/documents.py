"""Document submission endpoints for Verification Service."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.events.base import Event
from shared.events.kafka_bus import get_event_bus
from shared.utils.logging import get_logger

from ..document_utils import (
    AutomatedChecks,
    DocumentEncryption,
    DocumentValidator,
)
from ..models import VerificationDocumentDB, VerificationQueueDB, VerificationHistoryDB
from ..schemas import DocumentSubmissionResponse

logger = get_logger(__name__)
router = APIRouter()

# Valid document types
VALID_DOCUMENT_TYPES = {
    "drivers_license",
    "vehicle_registration",
    "insurance",
    "government_id",
}


@router.post(
    "/documents",
    response_model=DocumentSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_document(
    user_id: Annotated[str, Form()],
    document_type: Annotated[str, Form()],
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> DocumentSubmissionResponse:
    """Submit a verification document.

    Args:
        user_id: User identifier
        document_type: Type of document (drivers_license, vehicle_registration, insurance, government_id)
        file: Uploaded file
        db: Database session

    Returns:
        Document submission response

    Raises:
        HTTPException: If validation fails
    """
    logger.info(
        "Document submission received",
        user_id=user_id,
        document_type=document_type,
        filename=file.filename,
    )

    # Validate document type
    if document_type not in VALID_DOCUMENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid document type. Must be one of: {', '.join(VALID_DOCUMENT_TYPES)}",
        )

    # Read file content
    try:
        content = await file.read()
    except Exception as e:
        logger.error("Failed to read uploaded file", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to read uploaded file",
        )

    # Validate file size
    is_valid, error_msg = DocumentValidator.validate_file_size(content)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error_msg,
        )

    # Validate file format
    is_valid, error_msg = DocumentValidator.validate_file_format(file.filename or "unknown", content)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error_msg,
        )

    # Extract metadata
    metadata = DocumentValidator.extract_metadata(file.filename or "unknown", content)

    # Encrypt document
    encryption_key = DocumentEncryption.generate_key()
    key_id = DocumentEncryption.generate_key_id(user_id, document_type)
    encrypted_content = DocumentEncryption.encrypt_document(content, encryption_key)

    # TODO: Store encryption key securely (e.g., AWS KMS, HashiCorp Vault)
    # For now, we'll store it in the key_id field (NOT PRODUCTION READY)
    # In production, key_id should reference an external key management system

    # Run automated checks
    automated_checks_results = []
    requires_manual_review = False

    file_format = file.filename.lower().split(".")[-1] if file.filename else "unknown"

    # Quality check
    passed, details = AutomatedChecks.check_document_quality(content, file_format)
    automated_checks_results.append({
        "check": "quality",
        "passed": passed,
        "details": details,
    })
    if not passed:
        requires_manual_review = True

    # Completeness check
    passed, details = AutomatedChecks.check_document_completeness(content, file_format)
    automated_checks_results.append({
        "check": "completeness",
        "passed": passed,
        "details": details,
    })
    if not passed:
        requires_manual_review = True

    # Expiry check
    passed, details = AutomatedChecks.check_document_expiry(metadata)
    automated_checks_results.append({
        "check": "expiry",
        "passed": passed,
        "details": details,
    })
    if "manual review" in details.lower():
        requires_manual_review = True

    # Check if user already has a document of this type
    stmt = select(VerificationDocumentDB).where(
        VerificationDocumentDB.user_id == user_id,
        VerificationDocumentDB.document_type == document_type,
    )
    result = await db.execute(stmt)
    existing_doc = result.scalar_one_or_none()

    if existing_doc:
        # Update existing document
        existing_doc.file_name = file.filename or "unknown"
        existing_doc.file_size = len(content)
        existing_doc.file_format = file_format
        existing_doc.encrypted_data = encrypted_content
        existing_doc.encryption_key_id = key_id
        existing_doc.document_metadata = metadata
        existing_doc.verification_status = "pending"
        existing_doc.verification_notes = None
        existing_doc.verified_by = None
        existing_doc.verified_at = None
        existing_doc.automated_checks = {"checks": automated_checks_results}
        existing_doc.requires_manual_review = requires_manual_review
        existing_doc.submitted_at = datetime.utcnow()
        existing_doc.updated_at = datetime.utcnow()

        document_db = existing_doc
        logger.info("Updated existing document", document_id=document_db.id, user_id=user_id)
    else:
        # Create new document record
        document_db = VerificationDocumentDB(
            user_id=user_id,
            document_type=document_type,
            file_name=file.filename or "unknown",
            file_size=len(content),
            file_format=file_format,
            encrypted_data=encrypted_content,
            encryption_key_id=key_id,
            document_metadata=metadata,
            verification_status="pending",
            automated_checks={"checks": automated_checks_results},
            requires_manual_review=requires_manual_review,
        )
        db.add(document_db)
        await db.flush()
        logger.info("Created new document", document_id=document_db.id, user_id=user_id)

    # Add to verification queue
    queue_entry = VerificationQueueDB(
        user_id=user_id,
        document_id=document_db.id,
        status="queued",
        priority=1 if requires_manual_review else 0,
    )
    db.add(queue_entry)

    # Add to history
    history_entry = VerificationHistoryDB(
        user_id=user_id,
        document_id=document_db.id,
        event_type="document_submitted",
        old_status=None,
        new_status="pending",
        notes=f"Document submitted: {document_type}",
        metadata={"automated_checks": automated_checks_results},
    )
    db.add(history_entry)

    await db.commit()
    await db.refresh(document_db)

    logger.info(
        "Document submitted successfully",
        document_id=document_db.id,
        user_id=user_id,
        requires_manual_review=requires_manual_review,
    )

    # Emit event (async, don't wait)
    try:
        event_bus = get_event_bus()
        event = Event(
            event_type="verification.document_submitted",
            source_service="verification",
            data={
                "user_id": user_id,
                "document_id": document_db.id,
                "document_type": document_type,
                "requires_manual_review": requires_manual_review,
                "automated_checks": automated_checks_results,
            },
        )
        await event_bus.publish("verification.events", event)
    except Exception as e:
        logger.warning("Failed to publish event", error=str(e))

    return DocumentSubmissionResponse(
        document_id=document_db.id,
        user_id=user_id,
        document_type=document_type,
        status=document_db.verification_status,
        submitted_at=document_db.submitted_at,
    )


@router.get("/documents/{user_id}")
async def get_user_documents(
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get all documents for a user.

    Args:
        user_id: User identifier
        db: Database session

    Returns:
        List of user documents (without encrypted content)
    """
    stmt = select(VerificationDocumentDB).where(
        VerificationDocumentDB.user_id == user_id
    )
    result = await db.execute(stmt)
    documents = result.scalars().all()

    return [
        {
            "document_id": doc.id,
            "document_type": doc.document_type,
            "file_name": doc.file_name,
            "file_size": doc.file_size,
            "file_format": doc.file_format,
            "verification_status": doc.verification_status,
            "verification_notes": doc.verification_notes,
            "requires_manual_review": doc.requires_manual_review,
            "automated_checks": doc.automated_checks,
            "submitted_at": doc.submitted_at,
            "verified_at": doc.verified_at,
        }
        for doc in documents
    ]

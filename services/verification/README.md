# Verification Service

The Verification Service manages document verification for drivers and customers in the Transport Booking App. It handles document submission, automated checks, manual review workflows, and verification status tracking.

## Features

- **Document Submission**: Upload and securely store verification documents (driver license, vehicle registration, insurance, government ID)
- **Automated Checks**: Perform automated validation of document quality, completeness, and format
- **Verification Workflow**: Queue-based processing with manual review for edge cases
- **Status Tracking**: Real-time verification status for users
- **Event-Driven**: Emits events for verification status changes
- **Secure Storage**: Documents encrypted at rest with secure key management
- **Audit Trail**: Complete history of verification events

## API Endpoints

### Document Submission

- `POST /verification/documents` - Submit a verification document
- `GET /verification/documents/{user_id}` - Get all documents for a user

### Verification Workflow

- `GET /verification/queue` - Get verification queue items
- `POST /verification/queue/{queue_id}/process` - Start processing a queue item
- `POST /verification/review` - Review and approve/reject a document
- `POST /verification/auto-approve/{document_id}` - Auto-approve document that passed all checks

### Status & Resubmission

- `GET /verification/status/{user_id}` - Get verification status for a user
- `POST /verification/resubmit/{user_id}` - Request document resubmission
- `GET /verification/history/{user_id}` - Get verification history
- `GET /verification/stats` - Get verification statistics

### Health Check

- `GET /health` - Service health check

## Document Types

The service supports the following document types:

- `drivers_license` - Driver's license (required for drivers)
- `vehicle_registration` - Vehicle registration (required for drivers)
- `insurance` - Insurance documentation (required for drivers)
- `government_id` - Government-issued ID (required for all users)

## File Requirements

- **Formats**: PDF, JPG, JPEG, PNG
- **Max Size**: 10MB
- **Min Resolution**: 800px (shortest side) for images
- **Quality**: Clear, readable, not blurry

## Automated Checks

The service performs the following automated checks:

1. **Quality Check**: Validates image resolution and clarity
2. **Completeness Check**: Ensures document is readable and not blank
3. **Expiry Check**: Flags documents that may be expired (requires manual review)

Documents that fail automated checks or require manual review are flagged and added to the verification queue with higher priority.

## Verification States

- `pending` - Document submitted, awaiting review
- `approved` - Document verified and approved
- `rejected` - Document rejected (user can resubmit)

## Security

- Documents are encrypted at rest using Fernet symmetric encryption
- Encryption keys should be stored in a secure key management system (AWS KMS, HashiCorp Vault)
- All document access is logged for audit purposes
- File uploads are validated for size and format before processing

## Events

The service emits the following events:

- `verification.document_submitted` - When a document is submitted
- `verification.status_changed` - When a document status changes
- `verification.user_status_changed` - When a user's overall verification status changes

## Running the Service

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
export DATABASE_URL="postgresql+asyncpg://user:password@localhost:5432/transport_app"
export KAFKA_BOOTSTRAP_SERVERS="localhost:9092"

# Run the service
python -m services.verification.main
```

The service will start on port 8002.

## Database Tables

- `verification_documents` - Stores encrypted documents and verification status
- `verification_queue` - Queue for processing documents
- `verification_history` - Audit trail of verification events

## Requirements Mapping

This service implements the following requirements:

- **Requirement 2.2**: Driver document validation (license, registration, insurance)
- **Requirement 2.4**: 24-hour verification timeline
- **Requirement 2.5**: Verification status restrictions
- **Requirement 2.6**: Resubmission with failure reasons
- **Requirement 10.1**: Data protection and encryption

## Future Enhancements

- OCR integration for automatic document data extraction
- AI-powered document fraud detection
- Integration with government databases for real-time verification
- Biometric verification (facial recognition)
- Document expiry notifications and renewal reminders

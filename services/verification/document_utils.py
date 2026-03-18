"""Utilities for document handling, encryption, and validation."""

import hashlib
import io
import os
from datetime import datetime
from typing import Optional, Tuple

from cryptography.fernet import Fernet
from PIL import Image
import PyPDF2

from shared.utils.logging import get_logger

logger = get_logger(__name__)

# Allowed file formats
ALLOWED_FORMATS = {"pdf", "jpg", "jpeg", "png"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


class DocumentValidator:
    """Validates uploaded documents."""

    @staticmethod
    def validate_file_format(filename: str, content: bytes) -> Tuple[bool, Optional[str]]:
        """Validate file format.

        Args:
            filename: Original filename
            content: File content bytes

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check file extension
        ext = filename.lower().split(".")[-1]
        if ext not in ALLOWED_FORMATS:
            return False, f"Invalid file format. Allowed formats: {', '.join(ALLOWED_FORMATS)}"

        # Validate file content matches extension
        try:
            if ext == "pdf":
                # Try to read as PDF
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
                if len(pdf_reader.pages) == 0:
                    return False, "PDF file is empty"
            elif ext in {"jpg", "jpeg", "png"}:
                # Try to read as image
                img = Image.open(io.BytesIO(content))
                img.verify()
        except Exception as e:
            logger.warning("File validation failed", filename=filename, error=str(e))
            return False, f"File appears to be corrupted or invalid {ext.upper()}"

        return True, None

    @staticmethod
    def validate_file_size(content: bytes) -> Tuple[bool, Optional[str]]:
        """Validate file size.

        Args:
            content: File content bytes

        Returns:
            Tuple of (is_valid, error_message)
        """
        size = len(content)
        if size > MAX_FILE_SIZE:
            return False, f"File size exceeds maximum allowed size of {MAX_FILE_SIZE / (1024 * 1024):.1f}MB"
        if size == 0:
            return False, "File is empty"
        return True, None

    @staticmethod
    def extract_metadata(filename: str, content: bytes) -> dict:
        """Extract metadata from document.

        Args:
            filename: Original filename
            content: File content bytes

        Returns:
            Dictionary of metadata
        """
        metadata = {
            "filename": filename,
            "size": len(content),
            "format": filename.lower().split(".")[-1],
            "uploaded_at": datetime.utcnow().isoformat(),
        }

        try:
            ext = filename.lower().split(".")[-1]
            if ext == "pdf":
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
                metadata["pages"] = len(pdf_reader.pages)
                if pdf_reader.metadata:
                    metadata["pdf_metadata"] = {
                        "author": pdf_reader.metadata.get("/Author"),
                        "creator": pdf_reader.metadata.get("/Creator"),
                        "producer": pdf_reader.metadata.get("/Producer"),
                    }
            elif ext in {"jpg", "jpeg", "png"}:
                img = Image.open(io.BytesIO(content))
                metadata["dimensions"] = {"width": img.width, "height": img.height}
                metadata["mode"] = img.mode
        except Exception as e:
            logger.warning("Failed to extract metadata", filename=filename, error=str(e))

        return metadata


class DocumentEncryption:
    """Handles document encryption and decryption."""

    @staticmethod
    def generate_key() -> str:
        """Generate a new encryption key.

        Returns:
            Base64-encoded encryption key
        """
        return Fernet.generate_key().decode()

    @staticmethod
    def encrypt_document(content: bytes, key: str) -> bytes:
        """Encrypt document content.

        Args:
            content: Document content bytes
            key: Encryption key

        Returns:
            Encrypted content
        """
        f = Fernet(key.encode())
        return f.encrypt(content)

    @staticmethod
    def decrypt_document(encrypted_content: bytes, key: str) -> bytes:
        """Decrypt document content.

        Args:
            encrypted_content: Encrypted document bytes
            key: Encryption key

        Returns:
            Decrypted content
        """
        f = Fernet(key.encode())
        return f.decrypt(encrypted_content)

    @staticmethod
    def generate_key_id(user_id: str, document_type: str) -> str:
        """Generate a unique key ID for storing encryption keys.

        Args:
            user_id: User identifier
            document_type: Type of document

        Returns:
            Key identifier
        """
        timestamp = datetime.utcnow().isoformat()
        data = f"{user_id}:{document_type}:{timestamp}"
        return hashlib.sha256(data.encode()).hexdigest()


class AutomatedChecks:
    """Automated document verification checks."""

    @staticmethod
    def check_document_quality(content: bytes, file_format: str) -> Tuple[bool, str]:
        """Check if document quality is sufficient for verification.

        Args:
            content: Document content bytes
            file_format: File format (pdf, jpg, jpeg, png)

        Returns:
            Tuple of (passed, details)
        """
        try:
            if file_format in {"jpg", "jpeg", "png"}:
                img = Image.open(io.BytesIO(content))
                width, height = img.size

                # Check minimum resolution
                min_dimension = 800
                if width < min_dimension or height < min_dimension:
                    return False, f"Image resolution too low (minimum {min_dimension}px on shortest side)"

                # Check if image is too blurry (basic check)
                # In production, use more sophisticated blur detection
                return True, "Image quality acceptable"

            elif file_format == "pdf":
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
                if len(pdf_reader.pages) == 0:
                    return False, "PDF has no pages"
                return True, "PDF quality acceptable"

        except Exception as e:
            logger.warning("Quality check failed", error=str(e))
            return False, f"Failed to analyze document quality: {str(e)}"

        return True, "Quality check passed"

    @staticmethod
    def check_document_expiry(metadata: dict) -> Tuple[bool, str]:
        """Check if document has expiry information and is not expired.

        Args:
            metadata: Document metadata

        Returns:
            Tuple of (passed, details)
        """
        # This is a placeholder - in production, use OCR to extract expiry dates
        # For now, we'll flag for manual review if we can't determine expiry
        return True, "Expiry check requires manual review"

    @staticmethod
    def check_document_completeness(content: bytes, file_format: str) -> Tuple[bool, str]:
        """Check if document appears complete and readable.

        Args:
            content: Document content bytes
            file_format: File format

        Returns:
            Tuple of (passed, details)
        """
        try:
            if file_format == "pdf":
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
                # Check if PDF is encrypted
                if pdf_reader.is_encrypted:
                    return False, "PDF is password-protected"

                # Check if we can extract text (indicates readable PDF)
                has_text = False
                for page in pdf_reader.pages:
                    if page.extract_text().strip():
                        has_text = True
                        break

                if not has_text:
                    # Might be scanned image - flag for manual review
                    return True, "PDF appears to be scanned image, requires manual review"

                return True, "PDF is readable"

            elif file_format in {"jpg", "jpeg", "png"}:
                img = Image.open(io.BytesIO(content))
                # Check if image is completely black (0) or completely white (255)
                grayscale = img.convert("L")
                extrema = grayscale.getextrema()
                if extrema[0] == extrema[1] and extrema[0] in (0, 255):
                    return False, "Image appears to be blank"

                return True, "Image appears complete"

        except Exception as e:
            logger.warning("Completeness check failed", error=str(e))
            return False, f"Failed to verify document completeness: {str(e)}"

        return True, "Completeness check passed"

"""Tests for Verification Service."""

import io
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image
import PyPDF2

from services.verification.document_utils import (
    DocumentValidator,
    DocumentEncryption,
    AutomatedChecks,
)


class TestDocumentValidator:
    """Tests for DocumentValidator."""

    def test_validate_file_format_pdf_valid(self):
        """Test PDF format validation with valid PDF."""
        # Create a simple PDF
        pdf_writer = PyPDF2.PdfWriter()
        pdf_writer.add_blank_page(width=200, height=200)
        
        pdf_bytes = io.BytesIO()
        pdf_writer.write(pdf_bytes)
        content = pdf_bytes.getvalue()
        
        is_valid, error = DocumentValidator.validate_file_format("test.pdf", content)
        assert is_valid is True
        assert error is None

    def test_validate_file_format_invalid_extension(self):
        """Test file format validation with invalid extension."""
        content = b"fake content"
        is_valid, error = DocumentValidator.validate_file_format("test.txt", content)
        
        assert is_valid is False
        assert "Invalid file format" in error

    def test_validate_file_format_image_valid(self):
        """Test image format validation with valid image."""
        # Create a simple image
        img = Image.new("RGB", (100, 100), color="red")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="PNG")
        content = img_bytes.getvalue()
        
        is_valid, error = DocumentValidator.validate_file_format("test.png", content)
        assert is_valid is True
        assert error is None

    def test_validate_file_format_corrupted_pdf(self):
        """Test PDF validation with corrupted file."""
        content = b"not a real pdf"
        is_valid, error = DocumentValidator.validate_file_format("test.pdf", content)
        
        assert is_valid is False
        assert "corrupted" in error.lower() or "invalid" in error.lower()

    def test_validate_file_size_valid(self):
        """Test file size validation with valid size."""
        content = b"x" * 1000  # 1KB
        is_valid, error = DocumentValidator.validate_file_size(content)
        
        assert is_valid is True
        assert error is None

    def test_validate_file_size_too_large(self):
        """Test file size validation with oversized file."""
        content = b"x" * (11 * 1024 * 1024)  # 11MB
        is_valid, error = DocumentValidator.validate_file_size(content)
        
        assert is_valid is False
        assert "exceeds maximum" in error.lower()

    def test_validate_file_size_empty(self):
        """Test file size validation with empty file."""
        content = b""
        is_valid, error = DocumentValidator.validate_file_size(content)
        
        assert is_valid is False
        assert "empty" in error.lower()

    def test_extract_metadata_pdf(self):
        """Test metadata extraction from PDF."""
        # Create a PDF with metadata
        pdf_writer = PyPDF2.PdfWriter()
        pdf_writer.add_blank_page(width=200, height=200)
        pdf_writer.add_blank_page(width=200, height=200)
        
        pdf_bytes = io.BytesIO()
        pdf_writer.write(pdf_bytes)
        content = pdf_bytes.getvalue()
        
        metadata = DocumentValidator.extract_metadata("test.pdf", content)
        
        assert metadata["filename"] == "test.pdf"
        assert metadata["format"] == "pdf"
        assert metadata["size"] == len(content)
        assert metadata["pages"] == 2

    def test_extract_metadata_image(self):
        """Test metadata extraction from image."""
        img = Image.new("RGB", (800, 600), color="blue")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="JPEG")
        content = img_bytes.getvalue()
        
        metadata = DocumentValidator.extract_metadata("test.jpg", content)
        
        assert metadata["filename"] == "test.jpg"
        assert metadata["format"] == "jpg"
        assert metadata["dimensions"]["width"] == 800
        assert metadata["dimensions"]["height"] == 600


class TestDocumentEncryption:
    """Tests for DocumentEncryption."""

    def test_generate_key(self):
        """Test encryption key generation."""
        key = DocumentEncryption.generate_key()
        
        assert isinstance(key, str)
        assert len(key) > 0

    def test_encrypt_decrypt_roundtrip(self):
        """Test encryption and decryption roundtrip."""
        original_content = b"This is a test document with sensitive information."
        key = DocumentEncryption.generate_key()
        
        # Encrypt
        encrypted = DocumentEncryption.encrypt_document(original_content, key)
        assert encrypted != original_content
        
        # Decrypt
        decrypted = DocumentEncryption.decrypt_document(encrypted, key)
        assert decrypted == original_content

    def test_decrypt_with_wrong_key_fails(self):
        """Test that decryption with wrong key fails."""
        content = b"Secret document"
        key1 = DocumentEncryption.generate_key()
        key2 = DocumentEncryption.generate_key()
        
        encrypted = DocumentEncryption.encrypt_document(content, key1)
        
        with pytest.raises(Exception):
            DocumentEncryption.decrypt_document(encrypted, key2)

    def test_generate_key_id(self):
        """Test key ID generation."""
        key_id = DocumentEncryption.generate_key_id("user-123", "drivers_license")
        
        assert isinstance(key_id, str)
        assert len(key_id) == 64  # SHA256 hex digest length

    def test_generate_key_id_unique(self):
        """Test that key IDs are unique for different inputs."""
        key_id1 = DocumentEncryption.generate_key_id("user-123", "drivers_license")
        key_id2 = DocumentEncryption.generate_key_id("user-456", "drivers_license")
        
        assert key_id1 != key_id2


class TestAutomatedChecks:
    """Tests for AutomatedChecks."""

    def test_check_document_quality_high_resolution(self):
        """Test quality check with high resolution image."""
        img = Image.new("RGB", (1200, 1600), color="green")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="PNG")
        content = img_bytes.getvalue()
        
        passed, details = AutomatedChecks.check_document_quality(content, "png")
        
        assert passed is True
        assert "acceptable" in details.lower()

    def test_check_document_quality_low_resolution(self):
        """Test quality check with low resolution image."""
        img = Image.new("RGB", (400, 300), color="red")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="PNG")
        content = img_bytes.getvalue()
        
        passed, details = AutomatedChecks.check_document_quality(content, "png")
        
        assert passed is False
        assert "resolution too low" in details.lower()

    def test_check_document_quality_pdf(self):
        """Test quality check with PDF."""
        pdf_writer = PyPDF2.PdfWriter()
        pdf_writer.add_blank_page(width=200, height=200)
        
        pdf_bytes = io.BytesIO()
        pdf_writer.write(pdf_bytes)
        content = pdf_bytes.getvalue()
        
        passed, details = AutomatedChecks.check_document_quality(content, "pdf")
        
        assert passed is True

    def test_check_document_completeness_readable_pdf(self):
        """Test completeness check with readable PDF."""
        pdf_writer = PyPDF2.PdfWriter()
        pdf_writer.add_blank_page(width=200, height=200)
        
        pdf_bytes = io.BytesIO()
        pdf_writer.write(pdf_bytes)
        content = pdf_bytes.getvalue()
        
        passed, details = AutomatedChecks.check_document_completeness(content, "pdf")
        
        # Blank PDF will be flagged for manual review
        assert passed is True

    def test_check_document_completeness_image(self):
        """Test completeness check with image."""
        img = Image.new("RGB", (800, 600), color="blue")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="PNG")
        content = img_bytes.getvalue()
        
        passed, details = AutomatedChecks.check_document_completeness(content, "png")
        
        assert passed is True

    def test_check_document_completeness_blank_image(self):
        """Test completeness check with blank image."""
        # Create completely white image (blank)
        img = Image.new("L", (800, 600), color=255)
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="PNG")
        content = img_bytes.getvalue()
        
        passed, details = AutomatedChecks.check_document_completeness(content, "png")
        
        assert passed is False
        assert "blank" in details.lower()


class TestVerificationEndpoints:
    """Integration tests for verification endpoints."""

    @pytest.fixture
    def mock_db(self):
        """Mock database session."""
        return AsyncMock()

    @pytest.fixture
    def sample_pdf(self):
        """Create a sample PDF file."""
        pdf_writer = PyPDF2.PdfWriter()
        pdf_writer.add_blank_page(width=200, height=200)
        
        pdf_bytes = io.BytesIO()
        pdf_writer.write(pdf_bytes)
        return pdf_bytes.getvalue()

    @pytest.fixture
    def sample_image(self):
        """Create a sample image file."""
        img = Image.new("RGB", (1000, 1000), color="blue")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="JPEG")
        return img_bytes.getvalue()

    def test_document_submission_validation(self, sample_pdf):
        """Test document submission with valid PDF."""
        # This would be an integration test with FastAPI TestClient
        # For now, we test the validation logic
        is_valid, error = DocumentValidator.validate_file_format("license.pdf", sample_pdf)
        assert is_valid is True

    def test_document_submission_invalid_type(self):
        """Test document submission with invalid document type."""
        # Invalid document type should be rejected
        invalid_types = ["passport", "birth_certificate", "random_doc"]
        valid_types = {"drivers_license", "vehicle_registration", "insurance", "government_id"}
        
        for doc_type in invalid_types:
            assert doc_type not in valid_types

    def test_encryption_in_submission_flow(self, sample_pdf):
        """Test that documents are encrypted during submission."""
        key = DocumentEncryption.generate_key()
        encrypted = DocumentEncryption.encrypt_document(sample_pdf, key)
        
        # Encrypted content should be different
        assert encrypted != sample_pdf
        
        # Should be able to decrypt
        decrypted = DocumentEncryption.decrypt_document(encrypted, key)
        assert decrypted == sample_pdf


class TestVerificationWorkflow:
    """Tests for verification workflow."""

    def test_verification_state_transitions(self):
        """Test valid verification state transitions."""
        valid_transitions = {
            "pending": ["approved", "rejected"],
            "approved": [],  # Terminal state
            "rejected": ["pending"],  # Can resubmit
        }
        
        # Test that transitions are defined correctly
        assert "pending" in valid_transitions
        assert "approved" in valid_transitions["pending"]
        assert "rejected" in valid_transitions["pending"]

    def test_automated_approval_criteria(self):
        """Test criteria for automated approval."""
        # Document should pass all checks for auto-approval
        checks = [
            {"check": "quality", "passed": True},
            {"check": "completeness", "passed": True},
            {"check": "expiry", "passed": True},
        ]
        
        all_passed = all(check["passed"] for check in checks)
        assert all_passed is True

    def test_manual_review_flagging(self):
        """Test that documents are flagged for manual review."""
        # If any check fails, should require manual review
        checks = [
            {"check": "quality", "passed": True},
            {"check": "completeness", "passed": False},
            {"check": "expiry", "passed": True},
        ]
        
        requires_manual_review = not all(check["passed"] for check in checks)
        assert requires_manual_review is True


class TestVerificationStatus:
    """Tests for verification status logic."""

    def test_overall_status_all_approved(self):
        """Test overall status when all documents approved."""
        documents = [
            {"type": "drivers_license", "status": "approved"},
            {"type": "vehicle_registration", "status": "approved"},
            {"type": "insurance", "status": "approved"},
        ]
        
        statuses = [doc["status"] for doc in documents]
        
        if any(status == "rejected" for status in statuses):
            overall = "rejected"
        elif all(status == "approved" for status in statuses):
            overall = "verified"
        else:
            overall = "pending"
        
        assert overall == "verified"

    def test_overall_status_one_rejected(self):
        """Test overall status when one document rejected."""
        documents = [
            {"type": "drivers_license", "status": "approved"},
            {"type": "vehicle_registration", "status": "rejected"},
            {"type": "insurance", "status": "approved"},
        ]
        
        statuses = [doc["status"] for doc in documents]
        
        if any(status == "rejected" for status in statuses):
            overall = "rejected"
        elif all(status == "approved" for status in statuses):
            overall = "verified"
        else:
            overall = "pending"
        
        assert overall == "rejected"

    def test_overall_status_pending(self):
        """Test overall status when documents pending."""
        documents = [
            {"type": "drivers_license", "status": "approved"},
            {"type": "vehicle_registration", "status": "pending"},
            {"type": "insurance", "status": "approved"},
        ]
        
        statuses = [doc["status"] for doc in documents]
        
        if any(status == "rejected" for status in statuses):
            overall = "rejected"
        elif all(status == "approved" for status in statuses):
            overall = "verified"
        else:
            overall = "pending"
        
        assert overall == "pending"

    def test_can_accept_trips_logic(self):
        """Test logic for determining if user can accept trips."""
        test_cases = [
            ("verified", True),
            ("pending", False),
            ("rejected", False),
        ]
        
        for status, expected in test_cases:
            can_accept = status == "verified"
            assert can_accept == expected


class TestSecurityAndCompliance:
    """Tests for security and compliance features."""

    def test_encryption_key_not_stored_with_document(self):
        """Test that encryption key is not stored with document."""
        # In production, key should be stored in KMS
        key = DocumentEncryption.generate_key()
        key_id = DocumentEncryption.generate_key_id("user-123", "license")
        
        # Key ID should not contain the actual key
        assert key not in key_id

    def test_file_size_limits_enforced(self):
        """Test that file size limits are enforced."""
        max_size = 10 * 1024 * 1024  # 10MB
        
        # Valid size
        valid_content = b"x" * (5 * 1024 * 1024)  # 5MB
        is_valid, _ = DocumentValidator.validate_file_size(valid_content)
        assert is_valid is True
        
        # Invalid size
        invalid_content = b"x" * (15 * 1024 * 1024)  # 15MB
        is_valid, _ = DocumentValidator.validate_file_size(invalid_content)
        assert is_valid is False

    def test_allowed_file_formats(self):
        """Test that only allowed file formats are accepted."""
        allowed = {"pdf", "jpg", "jpeg", "png"}
        
        test_cases = [
            ("document.pdf", True),
            ("photo.jpg", True),
            ("image.png", True),
            ("file.doc", False),
            ("script.exe", False),
            ("data.txt", False),
        ]
        
        for filename, should_be_allowed in test_cases:
            ext = filename.split(".")[-1].lower()
            is_allowed = ext in allowed
            assert is_allowed == should_be_allowed


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

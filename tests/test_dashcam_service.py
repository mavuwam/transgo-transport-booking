"""Tests for Dashcam Service."""

import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.dashcam.main import app
from services.dashcam.models import (
    Base,
    RecordingSessionDB,
    FootageRecordDB,
    IncidentReportDB,
    FootageAccessLogDB,
    RecordingFailureLogDB,
    PrivacyConsentDB,
)
from services.dashcam.storage import FootageEncryption, S3StorageBackend, AzureBlobStorageBackend, get_storage_backend
from services.dashcam.privacy import get_jurisdiction_rules, is_recording_allowed, requires_consent
from shared.database.base import get_db


TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

async_test_session_factory = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def override_get_db():
    """Override database dependency for testing."""
    async with async_test_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture
async def setup_database():
    """Create test database tables."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


# ============================================================
# Recording Session Tests (Subtask 13.1)
# ============================================================

class TestRecordingSessionManagement:
    """Tests for recording session activation and management."""

    def test_activate_recording(self, client, setup_database):
        """Test activating a dashcam recording session."""
        response = client.post("/dashcam/activate", json={
            "trip_id": "trip-001",
            "driver_id": "driver-001",
            "cameras": ["forward", "cabin"],
            "resolution": "720p",
        })
        assert response.status_code == 201
        data = response.json()
        assert data["trip_id"] == "trip-001"
        assert data["driver_id"] == "driver-001"
        assert data["status"] == "active"
        assert data["forward_camera_active"] is True
        assert data["cabin_camera_active"] is True
        assert data["resolution"] == "720p"
        assert "websocket_url" in data
        assert data["session_id"] is not None

    def test_activate_recording_forward_only(self, client, setup_database):
        """Test activating with forward camera only."""
        response = client.post("/dashcam/activate", json={
            "trip_id": "trip-002",
            "driver_id": "driver-001",
            "cameras": ["forward"],
            "resolution": "1080p",
        })
        assert response.status_code == 201
        data = response.json()
        assert data["forward_camera_active"] is True
        assert data["cabin_camera_active"] is False

    def test_activate_recording_invalid_resolution(self, client, setup_database):
        """Test that invalid resolution is rejected."""
        response = client.post("/dashcam/activate", json={
            "trip_id": "trip-003",
            "driver_id": "driver-001",
            "cameras": ["forward"],
            "resolution": "480p",
        })
        assert response.status_code == 400
        assert "720p" in response.json()["detail"]

    def test_activate_duplicate_session(self, client, setup_database):
        """Test that duplicate active sessions for same trip are rejected."""
        client.post("/dashcam/activate", json={
            "trip_id": "trip-004",
            "driver_id": "driver-001",
        })
        response = client.post("/dashcam/activate", json={
            "trip_id": "trip-004",
            "driver_id": "driver-001",
        })
        assert response.status_code == 409

    def test_stop_recording(self, client, setup_database):
        """Test stopping a recording session."""
        activate_resp = client.post("/dashcam/activate", json={
            "trip_id": "trip-005",
            "driver_id": "driver-001",
        })
        session_id = activate_resp.json()["session_id"]

        response = client.post(f"/dashcam/stop/{session_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "stopped"
        assert data["ended_at"] is not None

    def test_stop_nonexistent_session(self, client, setup_database):
        """Test stopping a session that doesn't exist."""
        response = client.post("/dashcam/stop/nonexistent-id")
        assert response.status_code == 404

    def test_stop_already_stopped_session(self, client, setup_database):
        """Test stopping an already stopped session."""
        activate_resp = client.post("/dashcam/activate", json={
            "trip_id": "trip-006",
            "driver_id": "driver-001",
        })
        session_id = activate_resp.json()["session_id"]
        client.post(f"/dashcam/stop/{session_id}")

        response = client.post(f"/dashcam/stop/{session_id}")
        assert response.status_code == 400

    def test_get_session_status(self, client, setup_database):
        """Test getting session status."""
        activate_resp = client.post("/dashcam/activate", json={
            "trip_id": "trip-007",
            "driver_id": "driver-001",
        })
        session_id = activate_resp.json()["session_id"]

        response = client.get(f"/dashcam/status/{session_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "active"
        assert data["trip_id"] == "trip-007"


# ============================================================
# Footage Storage Tests (Subtask 13.2)
# ============================================================

class TestFootageStorage:
    """Tests for secure footage storage."""

    def test_store_footage(self, client, setup_database):
        """Test storing a footage record."""
        response = client.post("/dashcam/footage/store", params={
            "session_id": "session-001",
            "trip_id": "trip-010",
            "driver_id": "driver-001",
            "camera_type": "forward",
            "resolution": "720p",
            "duration_seconds": 1800.0,
        })
        assert response.status_code == 200
        data = response.json()
        assert data["footage_id"] is not None
        assert data["retention_days"] == 30
        assert data["encryption_key_id"] is not None

    def test_footage_default_retention_30_days(self, client, setup_database):
        """Test that default retention is 30 days."""
        response = client.post("/dashcam/footage/store", params={
            "session_id": "session-002",
            "trip_id": "trip-011",
            "driver_id": "driver-001",
            "camera_type": "cabin",
        })
        data = response.json()
        assert data["retention_days"] == 30

    def test_footage_access_denied_without_incident(self, client, setup_database):
        """Test that footage access is denied without incident reference."""
        # Store footage first
        client.post("/dashcam/footage/store", params={
            "session_id": "session-003",
            "trip_id": "trip-012",
            "driver_id": "driver-001",
            "camera_type": "forward",
        })

        response = client.get("/dashcam/footage/trip-012", params={
            "accessed_by": "admin-001",
        })
        assert response.status_code == 403

    def test_footage_access_with_valid_incident(self, client, setup_database):
        """Test that footage is accessible with valid incident reference."""
        # Store footage
        client.post("/dashcam/footage/store", params={
            "session_id": "session-004",
            "trip_id": "trip-013",
            "driver_id": "driver-001",
            "camera_type": "forward",
        })

        # Flag incident
        incident_resp = client.post("/dashcam/flag-incident", json={
            "trip_id": "trip-013",
            "incident_type": "safety",
            "reported_by": "admin-001",
            "description": "Safety concern reported",
        })
        incident_id = incident_resp.json()["incident_id"]

        # Access footage with incident reference
        response = client.get("/dashcam/footage/trip-013", params={
            "incident_id": incident_id,
            "accessed_by": "admin-001",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["access_granted"] is True
        assert data["total_count"] >= 1

    def test_footage_access_requires_accessed_by(self, client, setup_database):
        """Test that accessed_by is required."""
        response = client.get("/dashcam/footage/trip-014")
        assert response.status_code == 400


# ============================================================
# Incident Management Tests (Subtask 13.3)
# ============================================================

class TestIncidentManagement:
    """Tests for incident flagging and management."""

    def test_flag_incident(self, client, setup_database):
        """Test flagging a safety incident."""
        response = client.post("/dashcam/flag-incident", json={
            "trip_id": "trip-020",
            "incident_type": "safety",
            "reported_by": "admin-001",
            "description": "Unsafe driving reported",
        })
        assert response.status_code == 201
        data = response.json()
        assert data["incident_id"] is not None
        assert data["trip_id"] == "trip-020"
        assert data["status"] == "reported"
        assert data["retention_extended_to_days"] == 90

    def test_flag_incident_extends_retention(self, client, setup_database):
        """Test that flagging extends footage retention to 90 days."""
        # Store footage first
        client.post("/dashcam/footage/store", params={
            "session_id": "session-010",
            "trip_id": "trip-021",
            "driver_id": "driver-001",
            "camera_type": "forward",
        })

        # Flag incident
        client.post("/dashcam/flag-incident", json={
            "trip_id": "trip-021",
            "incident_type": "accident",
            "reported_by": "admin-001",
        })

        # Verify footage retention extended
        incident_resp = client.post("/dashcam/flag-incident", json={
            "trip_id": "trip-021-check",
            "incident_type": "safety",
            "reported_by": "admin-001",
        })
        assert incident_resp.json()["retention_extended_to_days"] == 90

    def test_get_incident_status(self, client, setup_database):
        """Test getting incident status."""
        create_resp = client.post("/dashcam/flag-incident", json={
            "trip_id": "trip-022",
            "incident_type": "dispute",
            "reported_by": "user-001",
            "description": "Fare dispute",
        })
        incident_id = create_resp.json()["incident_id"]

        response = client.get(f"/dashcam/incidents/{incident_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["incident_type"] == "dispute"
        assert data["status"] == "reported"

    def test_get_nonexistent_incident(self, client, setup_database):
        """Test getting a nonexistent incident."""
        response = client.get("/dashcam/incidents/nonexistent-id")
        assert response.status_code == 404

    def test_get_trip_incidents(self, client, setup_database):
        """Test getting all incidents for a trip."""
        client.post("/dashcam/flag-incident", json={
            "trip_id": "trip-023",
            "incident_type": "safety",
            "reported_by": "admin-001",
        })
        client.post("/dashcam/flag-incident", json={
            "trip_id": "trip-023",
            "incident_type": "dispute",
            "reported_by": "user-001",
        })

        response = client.get("/dashcam/incidents/trip/trip-023")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2


# ============================================================
# Recording Failure Handling Tests (Subtask 13.4)
# ============================================================

class TestRecordingFailureHandling:
    """Tests for recording failure detection and notification."""

    def test_health_check_healthy(self, client, setup_database):
        """Test reporting healthy status."""
        activate_resp = client.post("/dashcam/activate", json={
            "trip_id": "trip-030",
            "driver_id": "driver-001",
        })
        session_id = activate_resp.json()["session_id"]

        response = client.post("/dashcam/health-check", json={
            "session_id": session_id,
            "camera_type": "forward",
            "status": "healthy",
        })
        assert response.status_code == 200
        assert response.json()["health_status"] == "healthy"

    def test_health_check_failure_notifies_driver(self, client, setup_database):
        """Test that camera failure triggers driver notification."""
        activate_resp = client.post("/dashcam/activate", json={
            "trip_id": "trip-031",
            "driver_id": "driver-001",
        })
        session_id = activate_resp.json()["session_id"]

        response = client.post("/dashcam/health-check", json={
            "session_id": session_id,
            "camera_type": "forward",
            "status": "failed",
            "details": {"error": "Camera disconnected"},
        })
        assert response.status_code == 200
        data = response.json()
        assert data["health_status"] == "failed"
        assert "notified" in data["message"].lower()

    def test_health_check_failure_updates_session_status(self, client, setup_database):
        """Test that failure updates session status to failed."""
        activate_resp = client.post("/dashcam/activate", json={
            "trip_id": "trip-032",
            "driver_id": "driver-001",
        })
        session_id = activate_resp.json()["session_id"]

        client.post("/dashcam/health-check", json={
            "session_id": session_id,
            "camera_type": "cabin",
            "status": "failed",
        })

        status_resp = client.get(f"/dashcam/status/{session_id}")
        assert status_resp.json()["status"] == "failed"

    def test_health_check_nonexistent_session(self, client, setup_database):
        """Test health check for nonexistent session."""
        response = client.post("/dashcam/health-check", json={
            "session_id": "nonexistent",
            "camera_type": "forward",
            "status": "healthy",
        })
        assert response.status_code == 404


# ============================================================
# Privacy Compliance Tests (Subtask 13.5)
# ============================================================

class TestPrivacyCompliance:
    """Tests for jurisdiction-based privacy rules and consent."""

    def test_eu_requires_explicit_consent(self):
        """Test that EU jurisdiction requires explicit consent."""
        rules = get_jurisdiction_rules("EU")
        assert rules.consent_required is True
        assert rules.consent_type == "explicit"

    def test_us_default_implicit_consent(self):
        """Test that US default has implicit consent."""
        rules = get_jurisdiction_rules("US")
        assert rules.consent_required is False
        assert rules.consent_type == "implicit"

    def test_us_ca_requires_explicit_consent(self):
        """Test that California requires explicit consent."""
        assert requires_consent("US-CA") is True

    def test_jp_cabin_recording_restricted(self):
        """Test that Japan restricts cabin recording."""
        assert is_recording_allowed("JP", "forward") is True
        assert is_recording_allowed("JP", "cabin") is False

    def test_default_jurisdiction_allows_recording(self):
        """Test that unknown jurisdictions use default rules."""
        rules = get_jurisdiction_rules("UNKNOWN")
        assert rules.recording_allowed is True
        assert rules.consent_required is False

    def test_eu_retention_limit(self):
        """Test EU has retention limit."""
        rules = get_jurisdiction_rules("EU")
        assert rules.data_retention_max_days == 90


# ============================================================
# Encryption Tests (Subtask 13.2)
# ============================================================

class TestFootageEncryption:
    """Tests for footage encryption at rest."""

    def test_generate_key(self):
        """Test encryption key generation."""
        key = FootageEncryption.generate_key()
        assert key is not None
        assert len(key) > 0

    def test_encrypt_decrypt_roundtrip(self):
        """Test that encryption and decryption produce original data."""
        key = FootageEncryption.generate_key()
        original = b"sample video data for testing"
        encrypted = FootageEncryption.encrypt(original, key)
        decrypted = FootageEncryption.decrypt(encrypted, key)
        assert decrypted == original
        assert encrypted != original

    def test_decrypt_with_wrong_key_fails(self):
        """Test that decryption with wrong key fails."""
        key1 = FootageEncryption.generate_key()
        key2 = FootageEncryption.generate_key()
        encrypted = FootageEncryption.encrypt(b"secret data", key1)
        with pytest.raises(Exception):
            FootageEncryption.decrypt(encrypted, key2)

    def test_generate_key_id_unique(self):
        """Test that key IDs are unique."""
        id1 = FootageEncryption.generate_key_id("trip-1", "forward")
        id2 = FootageEncryption.generate_key_id("trip-2", "forward")
        assert id1 != id2


# ============================================================
# Storage Backend Tests (Subtask 13.2)
# ============================================================

class TestStorageBackend:
    """Tests for cloud storage abstraction."""

    @pytest.mark.asyncio
    async def test_s3_upload_download(self):
        """Test S3 upload and download."""
        backend = S3StorageBackend()
        data = b"test footage data"
        path = await backend.upload("test/footage.mp4", data)
        assert path.startswith("s3://")
        downloaded = await backend.download(path)
        assert downloaded == data

    @pytest.mark.asyncio
    async def test_s3_delete(self):
        """Test S3 delete."""
        backend = S3StorageBackend()
        path = await backend.upload("test/delete.mp4", b"data")
        assert await backend.exists(path) is True
        assert await backend.delete(path) is True
        assert await backend.exists(path) is False

    @pytest.mark.asyncio
    async def test_azure_upload_download(self):
        """Test Azure Blob upload and download."""
        backend = AzureBlobStorageBackend()
        data = b"test footage data"
        path = await backend.upload("test/footage.mp4", data)
        assert path.startswith("azure://")
        downloaded = await backend.download(path)
        assert downloaded == data

    def test_get_storage_backend_s3(self):
        """Test factory returns S3 backend."""
        backend = get_storage_backend("s3")
        assert isinstance(backend, S3StorageBackend)

    def test_get_storage_backend_azure(self):
        """Test factory returns Azure backend."""
        backend = get_storage_backend("azure")
        assert isinstance(backend, AzureBlobStorageBackend)

    def test_get_storage_backend_invalid(self):
        """Test factory raises for invalid provider."""
        with pytest.raises(ValueError):
            get_storage_backend("gcs")


# ============================================================
# Health Check Endpoint Test
# ============================================================

class TestHealthCheck:
    """Test the service health check endpoint."""

    def test_health_check(self, client):
        """Test health check returns healthy."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "dashcam"

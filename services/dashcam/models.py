"""SQLAlchemy database models for Dashcam Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text, JSON, Float
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class RecordingSessionDB(Base):
    """Recording session database model."""

    __tablename__ = "recording_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # Recording status
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)

    # Camera streams
    forward_camera_active: Mapped[bool] = mapped_column(Boolean, default=False)
    cabin_camera_active: Mapped[bool] = mapped_column(Boolean, default=False)
    resolution: Mapped[str] = mapped_column(String(10), nullable=False, default="720p")

    # Health monitoring
    last_health_check: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    health_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    failure_count: Mapped[int] = mapped_column(Integer, default=0)

    # Timestamps
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class FootageRecordDB(Base):
    """Footage storage record database model."""

    __tablename__ = "footage_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    footage_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # Storage details
    camera_type: Mapped[str] = mapped_column(String(20), nullable=False)  # forward / cabin
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="s3")
    file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    resolution: Mapped[str] = mapped_column(String(10), nullable=False, default="720p")

    # Encryption
    encrypted: Mapped[bool] = mapped_column(Boolean, default=True)
    encryption_key_id: Mapped[str] = mapped_column(String(100), nullable=False)

    # Retention
    retention_days: Mapped[int] = mapped_column(Integer, default=30)
    retention_expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    incident_flagged: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    # Trip metadata
    trip_metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Timestamps
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class IncidentReportDB(Base):
    """Incident report database model."""

    __tablename__ = "dashcam_incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    footage_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)

    # Incident details
    reported_by: Mapped[str] = mapped_column(String(36), nullable=False)
    incident_type: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="reported", index=True)

    # Retention extension
    original_retention_days: Mapped[int] = mapped_column(Integer, default=30)
    extended_retention_days: Mapped[int] = mapped_column(Integer, default=90)

    # Timestamps
    reported_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class FootageAccessLogDB(Base):
    """Audit log for footage access."""

    __tablename__ = "footage_access_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    footage_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    accessed_by: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    access_type: Mapped[str] = mapped_column(String(20), nullable=False)  # view / download
    incident_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    jurisdiction: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    access_granted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    denial_reason: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    accessed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class RecordingFailureLogDB(Base):
    """Log of recording failures for support team."""

    __tablename__ = "recording_failure_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    failure_type: Mapped[str] = mapped_column(String(50), nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    driver_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class PrivacyConsentDB(Base):
    """Privacy consent records for dashcam recording."""

    __tablename__ = "dashcam_privacy_consents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    jurisdiction: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    consent_type: Mapped[str] = mapped_column(String(30), nullable=False)  # recording / cabin_recording
    consented: Mapped[bool] = mapped_column(Boolean, nullable=False)
    consented_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

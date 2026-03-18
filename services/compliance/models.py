"""SQLAlchemy database models for Compliance Monitor Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, Integer, String, Text, Boolean, JSON
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class DataDeletionRequestDB(Base):
    """User data deletion request."""

    __tablename__ = "data_deletion_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    deadline_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    preserved_records: Mapped[Optional[str]] = mapped_column(JSON, nullable=True)
    audit_trail: Mapped[Optional[str]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class AuditLogDB(Base):
    """Data access audit log."""

    __tablename__ = "compliance_audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(200), nullable=False)
    accessor_id: Mapped[str] = mapped_column(String(36), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(10), nullable=False)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class DriverWorkingHoursDB(Base):
    """Driver working hours tracking."""

    __tablename__ = "driver_working_hours"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    hours_worked: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(10), nullable=False)
    max_hours_allowed: Mapped[float] = mapped_column(Float, nullable=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    blocked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class InsuranceRecordDB(Base):
    """Driver insurance verification records."""

    __tablename__ = "insurance_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    policy_number: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[str] = mapped_column(String(200), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class JurisdictionRuleDB(Base):
    """Jurisdiction-specific compliance rules."""

    __tablename__ = "jurisdiction_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    jurisdiction: Mapped[str] = mapped_column(String(10), nullable=False, unique=True, index=True)
    regulation_framework: Mapped[str] = mapped_column(String(50), nullable=False)
    max_driver_hours: Mapped[float] = mapped_column(Float, default=12.0, nullable=False)
    min_customer_age: Mapped[int] = mapped_column(Integer, default=18, nullable=False)
    min_driver_age: Mapped[int] = mapped_column(Integer, default=21, nullable=False)
    service_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_dashcam_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_retention_years: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    rules: Mapped[Optional[str]] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class PrivacyPolicyDB(Base):
    """Multi-language privacy policies."""

    __tablename__ = "privacy_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    language: Mapped[str] = mapped_column(String(10), nullable=False, unique=True, index=True)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    effective_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

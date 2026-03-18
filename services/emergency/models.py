"""SQLAlchemy database models for Emergency Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, String, Text, Boolean, JSON
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class EmergencyIncidentDB(Base):
    """Emergency incident database model."""

    __tablename__ = "emergency_incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    emergency_type: Mapped[str] = mapped_column(String(50), default="general", nullable=False)
    emergency_services_notified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    safety_team_notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    emergency_services_notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    dashcam_footage_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    communication_logs_preserved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    trip_data_preserved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    emergency_contacts_shared: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    resolved_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    location_history: Mapped[Optional[str]] = mapped_column(JSON, nullable=True)
    activated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

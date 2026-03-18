"""SQLAlchemy database models for Lost Item Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class LostItemReportDB(Base):
    """Lost item report database model."""

    __tablename__ = "lost_item_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    reporter_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    item_description: Mapped[str] = mapped_column(Text, nullable=False)
    item_category: Mapped[str] = mapped_column(String(50), nullable=False)
    contact_preference: Mapped[str] = mapped_column(String(30), default="in_app", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="reported", nullable=False, index=True)
    driver_notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    found_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    returned_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    closure_reason: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    return_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    has_dashcam_footage: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

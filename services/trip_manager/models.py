"""SQLAlchemy database models for Trip Manager Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class TripRecordDB(Base):
    """Immutable completed trip record (Requirement 7.1)."""

    __tablename__ = "trip_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    booking_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    customer_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # Trip details
    trip_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    vehicle_model: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    vehicle_plate: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    vehicle_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Locations
    pickup_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    dropoff_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Route
    route_geometry: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    # Timestamps
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Fares
    base_fare: Mapped[float] = mapped_column(Float, nullable=False)
    distance_fare: Mapped[float] = mapped_column(Float, nullable=False)
    time_fare: Mapped[float] = mapped_column(Float, nullable=False)
    surge_multiplier: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    total_fare: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False)

    # Metadata
    dashcam_footage_available: Mapped[bool] = mapped_column(Boolean, default=False)
    emergency_activated: Mapped[bool] = mapped_column(Boolean, default=False)

    # Retention policy (Requirement 7.5)
    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Record timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False, index=True
    )

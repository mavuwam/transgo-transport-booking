"""SQLAlchemy database models for Map Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class DriverLocationHistoryDB(Base):
    """Driver location history for completed trips (Requirement 13.10)."""

    __tablename__ = "driver_location_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    trip_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    booking_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    heading: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    accuracy_meters: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class RouteDB(Base):
    """Stored routes for trips (Requirements 13.3, 13.10)."""

    __tablename__ = "routes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    trip_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    booking_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)

    # Origin
    origin_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    origin_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    origin_address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Destination
    dest_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    dest_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    dest_address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Route details
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    traffic_condition: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    route_geometry: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Deviation tracking
    deviation_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    deviation_distance_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class ETADB(Base):
    """ETA records for active trips (Requirements 13.4, 13.5)."""

    __tablename__ = "etas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    route_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    booking_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    driver_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)

    # Destination
    dest_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    dest_longitude: Mapped[float] = mapped_column(Float, nullable=False)

    # ETA details
    estimated_arrival_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    distance_remaining_km: Mapped[float] = mapped_column(Float, nullable=False)
    traffic_delay_minutes: Mapped[int] = mapped_column(Integer, default=0)
    confidence_level: Mapped[float] = mapped_column(Float, default=0.9)

    # Timestamps
    last_updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

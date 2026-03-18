"""SQLAlchemy database models for AI Engine Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, Integer, String, Text, Boolean, JSON
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class DemandPredictionDB(Base):
    """Demand prediction record."""

    __tablename__ = "demand_predictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    location_lat: Mapped[float] = mapped_column(Float, nullable=False)
    location_lng: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_demand: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    time_window_start: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    time_window_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class UserPreferenceDB(Base):
    """Learned user preferences."""

    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    preferred_vehicle: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    preferred_payment: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    avg_trip_distance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    peak_hours: Mapped[Optional[str]] = mapped_column(JSON, nullable=True)
    frequent_destinations: Mapped[Optional[str]] = mapped_column(JSON, nullable=True)
    total_trips_analyzed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class PricingModelDB(Base):
    """Dynamic pricing records."""

    __tablename__ = "pricing_models"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    location_lat: Mapped[float] = mapped_column(Float, nullable=False)
    location_lng: Mapped[float] = mapped_column(Float, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(30), nullable=False)
    base_price: Mapped[float] = mapped_column(Float, nullable=False)
    surge_multiplier: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    demand_factor: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    final_price: Mapped[float] = mapped_column(Float, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    valid_until: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class FraudAlertDB(Base):
    """Fraud and safety detection alerts."""

    __tablename__ = "fraud_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    alert_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    trip_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class SafetyScoreDB(Base):
    """Driver safety scores from dashcam analysis."""

    __tablename__ = "safety_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    driver_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    harsh_braking_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rapid_acceleration_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    speeding_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    distraction_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    trips_analyzed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    coaching_recommendations: Mapped[Optional[str]] = mapped_column(JSON, nullable=True)
    last_updated: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

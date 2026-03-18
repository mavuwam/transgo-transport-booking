"""SQLAlchemy database models for Rating System Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class RatingDB(Base):
    """Rating database model."""

    __tablename__ = "ratings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    trip_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    rating_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    rater_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    ratee_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    stars: Mapped[int] = mapped_column(Integer, nullable=False)
    feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trip_completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    rating_window_expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class RatingAggregateDB(Base):
    """Aggregated rating statistics for a user."""

    __tablename__ = "rating_aggregates"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    total_ratings: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    average_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    one_star_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    two_star_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    three_star_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    four_star_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    five_star_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    flagged_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_updated: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

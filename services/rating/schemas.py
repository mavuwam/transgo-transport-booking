"""Pydantic schemas for Rating System Service."""

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field

from shared.models.enums import RatingType


# --- Rating submission schemas ---

class RatingSubmitRequest(BaseModel):
    """Request to submit a rating."""
    trip_id: str = Field(..., min_length=1)
    rating_type: RatingType
    rater_id: str = Field(..., min_length=1)
    ratee_id: str = Field(..., min_length=1)
    stars: int = Field(..., ge=1, le=5, description="Rating on 5-star scale (1-5)")
    feedback: Optional[str] = Field(None, max_length=1000)
    trip_completed_at: datetime = Field(..., description="When the trip was completed")


class RatingResponse(BaseModel):
    """Rating response model."""
    id: str
    trip_id: str
    rating_type: RatingType
    rater_id: str
    ratee_id: str
    stars: int
    feedback: Optional[str] = None
    trip_completed_at: datetime
    rating_window_expires_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True


# --- Rating aggregation schemas ---

class RatingAggregateResponse(BaseModel):
    """Aggregated rating statistics for a user."""
    user_id: str
    user_role: str
    total_ratings: int
    average_rating: Optional[float] = None
    rating_distribution: dict
    positive_percentage: float
    negative_percentage: float
    is_flagged: bool = False
    last_updated: datetime

    class Config:
        from_attributes = True


# --- Monitoring schemas ---

class FlaggedDriverResponse(BaseModel):
    """Flagged driver account info."""
    user_id: str
    average_rating: Optional[float]
    total_ratings: int
    is_flagged: bool
    flagged_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class MonitoringRunResponse(BaseModel):
    """Response from running the monitoring job."""
    checked_count: int
    newly_flagged_count: int
    unflagged_count: int
    flagged_drivers: List[FlaggedDriverResponse]


class AggregationRunResponse(BaseModel):
    """Response from running the aggregation job."""
    users_updated: int


# --- Booking integration schemas ---

class DriverRatingPreview(BaseModel):
    """Rating preview shown during driver selection / booking confirmation."""
    driver_id: str
    average_rating: Optional[float] = None
    total_ratings: int = 0
    is_flagged: bool = False

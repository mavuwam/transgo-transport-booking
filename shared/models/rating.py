"""Rating and feedback models."""

from datetime import datetime, timedelta
from typing import Optional
from pydantic import Field, field_validator, model_validator
from .base import BaseModel, TimestampMixin
from .enums import RatingType


class Rating(TimestampMixin):
    """Rating model with 5-star scale validation."""

    id: Optional[str] = Field(None, description="Unique rating identifier")
    trip_id: str = Field(..., description="Associated trip ID")
    rating_type: RatingType = Field(..., description="Type of rating (customer to driver or vice versa)")
    rater_id: str = Field(..., description="ID of the user giving the rating")
    ratee_id: str = Field(..., description="ID of the user being rated")
    stars: int = Field(..., description="Rating on 5-star scale", ge=1, le=5)
    feedback: Optional[str] = Field(None, description="Optional written feedback")
    trip_completed_at: datetime = Field(..., description="When the trip was completed")
    rating_window_expires_at: Optional[datetime] = Field(None, description="When the rating window expires (24 hours after trip)")
    is_within_window: bool = Field(default=True, description="Whether rating was submitted within 24-hour window")

    @field_validator("stars")
    @classmethod
    def validate_stars(cls, v: int) -> int:
        """Validate rating is on 5-star scale (1-5)."""
        if v < 1 or v > 5:
            raise ValueError("Rating must be between 1 and 5 stars")
        return v

    @model_validator(mode="after")
    def validate_rating_window(self) -> "Rating":
        """Validate rating is submitted within 24-hour window."""
        # Calculate expiry time (24 hours after trip completion)
        expected_expiry = self.trip_completed_at + timedelta(hours=24)
        
        # Use object.__setattr__ to avoid validation recursion
        object.__setattr__(self, 'rating_window_expires_at', expected_expiry)
        
        # Check if rating was submitted within window
        object.__setattr__(self, 'is_within_window', self.created_at <= expected_expiry)
        
        return self

    @model_validator(mode="after")
    def validate_rating_type_consistency(self) -> "Rating":
        """Ensure rating type matches rater and ratee roles."""
        # Note: This validation would ideally check user roles from the database
        # For now, we just ensure the fields are present
        if not self.rater_id or not self.ratee_id:
            raise ValueError("Both rater_id and ratee_id must be provided")
        if self.rater_id == self.ratee_id:
            raise ValueError("User cannot rate themselves")
        return self

    def is_expired(self) -> bool:
        """Check if the rating window has expired."""
        return datetime.utcnow() > self.rating_window_expires_at

    def is_positive(self) -> bool:
        """Check if rating is positive (4-5 stars)."""
        return self.stars >= 4

    def is_negative(self) -> bool:
        """Check if rating is negative (1-2 stars)."""
        return self.stars <= 2


class Review(BaseModel):
    """Extended review with detailed feedback."""

    id: Optional[str] = Field(None, description="Unique review identifier")
    rating_id: str = Field(..., description="Associated rating ID")
    trip_id: str = Field(..., description="Associated trip ID")
    reviewer_id: str = Field(..., description="ID of the user writing the review")
    reviewee_id: str = Field(..., description="ID of the user being reviewed")
    title: Optional[str] = Field(None, description="Review title", max_length=100)
    content: str = Field(..., description="Review content", min_length=1, max_length=1000)
    is_public: bool = Field(default=True, description="Whether review is publicly visible")
    is_flagged: bool = Field(default=False, description="Whether review has been flagged for moderation")
    flagged_reason: Optional[str] = Field(None, description="Reason for flagging")
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str) -> str:
        """Validate review content is not empty."""
        stripped = v.strip()
        if not stripped:
            raise ValueError("Review content cannot be empty")
        return stripped


class RatingAggregate(BaseModel):
    """Aggregated rating statistics for a user."""

    user_id: str = Field(..., description="User ID for these statistics")
    user_role: str = Field(..., description="User role (customer or driver)")
    total_ratings: int = Field(default=0, description="Total number of ratings received", ge=0)
    average_rating: Optional[float] = Field(None, description="Average rating score", ge=0.0, le=5.0)
    one_star_count: int = Field(default=0, description="Number of 1-star ratings", ge=0)
    two_star_count: int = Field(default=0, description="Number of 2-star ratings", ge=0)
    three_star_count: int = Field(default=0, description="Number of 3-star ratings", ge=0)
    four_star_count: int = Field(default=0, description="Number of 4-star ratings", ge=0)
    five_star_count: int = Field(default=0, description="Number of 5-star ratings", ge=0)
    last_updated: datetime = Field(default_factory=datetime.utcnow)

    @model_validator(mode="after")
    def validate_counts(self) -> "RatingAggregate":
        """Validate that star counts sum to total ratings."""
        calculated_total = (
            self.one_star_count +
            self.two_star_count +
            self.three_star_count +
            self.four_star_count +
            self.five_star_count
        )
        
        if calculated_total != self.total_ratings:
            raise ValueError(
                f"Star counts ({calculated_total}) do not match total_ratings ({self.total_ratings})"
            )
        
        return self

    @model_validator(mode="after")
    def calculate_average(self) -> "RatingAggregate":
        """Calculate average rating from star counts."""
        if self.total_ratings == 0:
            # Use object.__setattr__ to avoid validation recursion
            object.__setattr__(self, 'average_rating', None)
        else:
            total_stars = (
                1 * self.one_star_count +
                2 * self.two_star_count +
                3 * self.three_star_count +
                4 * self.four_star_count +
                5 * self.five_star_count
            )
            object.__setattr__(self, 'average_rating', round(total_stars / self.total_ratings, 2))
        
        return self

    def add_rating(self, stars: int) -> None:
        """Add a new rating to the aggregate."""
        if stars < 1 or stars > 5:
            raise ValueError("Rating must be between 1 and 5 stars")
        
        # Use object.__setattr__ to avoid validation during incremental updates
        # Increment the appropriate star count
        if stars == 1:
            object.__setattr__(self, 'one_star_count', self.one_star_count + 1)
        elif stars == 2:
            object.__setattr__(self, 'two_star_count', self.two_star_count + 1)
        elif stars == 3:
            object.__setattr__(self, 'three_star_count', self.three_star_count + 1)
        elif stars == 4:
            object.__setattr__(self, 'four_star_count', self.four_star_count + 1)
        elif stars == 5:
            object.__setattr__(self, 'five_star_count', self.five_star_count + 1)
        
        object.__setattr__(self, 'total_ratings', self.total_ratings + 1)
        object.__setattr__(self, 'last_updated', datetime.utcnow())
        
        # Recalculate average
        total_stars = (
            1 * self.one_star_count +
            2 * self.two_star_count +
            3 * self.three_star_count +
            4 * self.four_star_count +
            5 * self.five_star_count
        )
        object.__setattr__(self, 'average_rating', round(total_stars / self.total_ratings, 2))

    def is_below_threshold(self, threshold: float = 3.5, min_ratings: int = 20) -> bool:
        """Check if average rating is below threshold with minimum rating count."""
        return (
            self.total_ratings >= min_ratings and
            self.average_rating is not None and
            self.average_rating < threshold
        )

    def get_rating_distribution(self) -> dict[int, int]:
        """Get distribution of ratings by star count."""
        return {
            1: self.one_star_count,
            2: self.two_star_count,
            3: self.three_star_count,
            4: self.four_star_count,
            5: self.five_star_count,
        }

    def get_positive_percentage(self) -> float:
        """Get percentage of positive ratings (4-5 stars)."""
        if self.total_ratings == 0:
            return 0.0
        positive_count = self.four_star_count + self.five_star_count
        return round((positive_count / self.total_ratings) * 100, 2)

    def get_negative_percentage(self) -> float:
        """Get percentage of negative ratings (1-2 stars)."""
        if self.total_ratings == 0:
            return 0.0
        negative_count = self.one_star_count + self.two_star_count
        return round((negative_count / self.total_ratings) * 100, 2)

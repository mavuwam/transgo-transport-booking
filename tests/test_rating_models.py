"""Unit tests for rating and feedback models."""

import pytest
from datetime import datetime, timedelta
from shared.models.rating import Rating, Review, RatingAggregate
from shared.models.enums import RatingType


class TestRating:
    """Test Rating model."""

    def test_valid_rating_creation(self):
        """Test creating a valid rating."""
        trip_completed = datetime.utcnow() - timedelta(hours=1)
        rating = Rating(
            trip_id="trip123",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=5,
            feedback="Excellent service!",
            trip_completed_at=trip_completed,
        )
        
        assert rating.stars == 5
        assert rating.feedback == "Excellent service!"
        assert rating.is_within_window is True
        assert rating.rating_window_expires_at == trip_completed + timedelta(hours=24)

    def test_rating_scale_validation_minimum(self):
        """Test rating must be at least 1 star."""
        trip_completed = datetime.utcnow()
        with pytest.raises(ValueError, match="greater than or equal to 1"):
            Rating(
                trip_id="trip123",
                rating_type=RatingType.CUSTOMER_TO_DRIVER,
                rater_id="customer123",
                ratee_id="driver456",
                stars=0,
                trip_completed_at=trip_completed,
            )

    def test_rating_scale_validation_maximum(self):
        """Test rating cannot exceed 5 stars."""
        trip_completed = datetime.utcnow()
        with pytest.raises(ValueError, match="less than or equal to 5"):
            Rating(
                trip_id="trip123",
                rating_type=RatingType.CUSTOMER_TO_DRIVER,
                rater_id="customer123",
                ratee_id="driver456",
                stars=6,
                trip_completed_at=trip_completed,
            )

    def test_rating_all_valid_star_values(self):
        """Test all valid star values (1-5)."""
        trip_completed = datetime.utcnow()
        for stars in range(1, 6):
            rating = Rating(
                trip_id="trip123",
                rating_type=RatingType.CUSTOMER_TO_DRIVER,
                rater_id="customer123",
                ratee_id="driver456",
                stars=stars,
                trip_completed_at=trip_completed,
            )
            assert rating.stars == stars

    def test_rating_window_within_24_hours(self):
        """Test rating submitted within 24-hour window."""
        trip_completed = datetime.utcnow() - timedelta(hours=12)
        rating = Rating(
            trip_id="trip123",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=4,
            trip_completed_at=trip_completed,
        )
        
        assert rating.is_within_window is True
        assert not rating.is_expired()

    def test_rating_window_expired(self):
        """Test rating window expiry detection."""
        trip_completed = datetime.utcnow() - timedelta(hours=25)
        rating = Rating(
            trip_id="trip123",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=4,
            trip_completed_at=trip_completed,
        )
        
        assert rating.is_expired()

    def test_rating_without_feedback(self):
        """Test rating can be created without feedback."""
        trip_completed = datetime.utcnow()
        rating = Rating(
            trip_id="trip123",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=3,
            trip_completed_at=trip_completed,
        )
        
        assert rating.feedback is None

    def test_rating_self_rating_validation(self):
        """Test user cannot rate themselves."""
        trip_completed = datetime.utcnow()
        with pytest.raises(ValueError, match="User cannot rate themselves"):
            Rating(
                trip_id="trip123",
                rating_type=RatingType.CUSTOMER_TO_DRIVER,
                rater_id="user123",
                ratee_id="user123",
                stars=5,
                trip_completed_at=trip_completed,
            )

    def test_rating_is_positive(self):
        """Test positive rating detection (4-5 stars)."""
        trip_completed = datetime.utcnow()
        rating_4 = Rating(
            trip_id="trip123",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=4,
            trip_completed_at=trip_completed,
        )
        rating_5 = Rating(
            trip_id="trip124",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=5,
            trip_completed_at=trip_completed,
        )
        rating_3 = Rating(
            trip_id="trip125",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=3,
            trip_completed_at=trip_completed,
        )
        
        assert rating_4.is_positive()
        assert rating_5.is_positive()
        assert not rating_3.is_positive()

    def test_rating_is_negative(self):
        """Test negative rating detection (1-2 stars)."""
        trip_completed = datetime.utcnow()
        rating_1 = Rating(
            trip_id="trip123",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=1,
            trip_completed_at=trip_completed,
        )
        rating_2 = Rating(
            trip_id="trip124",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=2,
            trip_completed_at=trip_completed,
        )
        rating_3 = Rating(
            trip_id="trip125",
            rating_type=RatingType.CUSTOMER_TO_DRIVER,
            rater_id="customer123",
            ratee_id="driver456",
            stars=3,
            trip_completed_at=trip_completed,
        )
        
        assert rating_1.is_negative()
        assert rating_2.is_negative()
        assert not rating_3.is_negative()

    def test_driver_to_customer_rating(self):
        """Test driver rating customer."""
        trip_completed = datetime.utcnow()
        rating = Rating(
            trip_id="trip123",
            rating_type=RatingType.DRIVER_TO_CUSTOMER,
            rater_id="driver456",
            ratee_id="customer123",
            stars=5,
            trip_completed_at=trip_completed,
        )
        
        assert rating.rating_type == RatingType.DRIVER_TO_CUSTOMER
        assert rating.rater_id == "driver456"
        assert rating.ratee_id == "customer123"


class TestReview:
    """Test Review model."""

    def test_valid_review_creation(self):
        """Test creating a valid review."""
        review = Review(
            rating_id="rating123",
            trip_id="trip123",
            reviewer_id="customer123",
            reviewee_id="driver456",
            title="Great driver!",
            content="Very professional and friendly service.",
        )
        
        assert review.title == "Great driver!"
        assert review.content == "Very professional and friendly service."
        assert review.is_public is True
        assert review.is_flagged is False

    def test_review_without_title(self):
        """Test review can be created without title."""
        review = Review(
            rating_id="rating123",
            trip_id="trip123",
            reviewer_id="customer123",
            reviewee_id="driver456",
            content="Good service overall.",
        )
        
        assert review.title is None
        assert review.content == "Good service overall."

    def test_review_empty_content_validation(self):
        """Test review content cannot be empty."""
        with pytest.raises(ValueError, match="String should have at least 1 character"):
            Review(
                rating_id="rating123",
                trip_id="trip123",
                reviewer_id="customer123",
                reviewee_id="driver456",
                content="",
            )

    def test_review_whitespace_content_validation(self):
        """Test review content cannot be only whitespace."""
        with pytest.raises(ValueError, match="String should have at least 1 character"):
            Review(
                rating_id="rating123",
                trip_id="trip123",
                reviewer_id="customer123",
                reviewee_id="driver456",
                content="   ",
            )

    def test_review_content_trimming(self):
        """Test review content is trimmed."""
        review = Review(
            rating_id="rating123",
            trip_id="trip123",
            reviewer_id="customer123",
            reviewee_id="driver456",
            content="  Good service  ",
        )
        
        assert review.content == "Good service"

    def test_review_flagging(self):
        """Test review flagging functionality."""
        review = Review(
            rating_id="rating123",
            trip_id="trip123",
            reviewer_id="customer123",
            reviewee_id="driver456",
            content="Inappropriate content",
            is_flagged=True,
            flagged_reason="Offensive language",
        )
        
        assert review.is_flagged is True
        assert review.flagged_reason == "Offensive language"

    def test_review_private_visibility(self):
        """Test review can be set as private."""
        review = Review(
            rating_id="rating123",
            trip_id="trip123",
            reviewer_id="customer123",
            reviewee_id="driver456",
            content="Private feedback",
            is_public=False,
        )
        
        assert review.is_public is False


class TestRatingAggregate:
    """Test RatingAggregate model."""

    def test_empty_aggregate_creation(self):
        """Test creating an empty rating aggregate."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
        )
        
        assert aggregate.total_ratings == 0
        assert aggregate.average_rating is None
        assert aggregate.one_star_count == 0
        assert aggregate.five_star_count == 0

    def test_aggregate_with_ratings(self):
        """Test aggregate with initial ratings."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
            total_ratings=5,
            one_star_count=0,
            two_star_count=1,
            three_star_count=1,
            four_star_count=1,
            five_star_count=2,
        )
        
        assert aggregate.total_ratings == 5
        assert aggregate.average_rating == 3.8  # (2 + 3 + 4 + 5 + 5) / 5

    def test_aggregate_count_validation(self):
        """Test star counts must sum to total ratings."""
        with pytest.raises(ValueError, match="Star counts .* do not match total_ratings"):
            RatingAggregate(
                user_id="driver123",
                user_role="driver",
                total_ratings=10,
                one_star_count=1,
                two_star_count=1,
                three_star_count=1,
                four_star_count=1,
                five_star_count=1,  # Only 5 ratings, but total_ratings is 10
            )

    def test_aggregate_average_calculation(self):
        """Test average rating calculation."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
            total_ratings=4,
            one_star_count=1,
            two_star_count=0,
            three_star_count=0,
            four_star_count=0,
            five_star_count=3,
        )
        
        # (1 + 5 + 5 + 5) / 4 = 4.0
        assert aggregate.average_rating == 4.0

    def test_aggregate_add_rating(self):
        """Test adding a rating to aggregate."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
        )
        
        aggregate.add_rating(5)
        assert aggregate.total_ratings == 1
        assert aggregate.five_star_count == 1
        assert aggregate.average_rating == 5.0
        
        aggregate.add_rating(3)
        assert aggregate.total_ratings == 2
        assert aggregate.three_star_count == 1
        assert aggregate.average_rating == 4.0  # (5 + 3) / 2

    def test_aggregate_add_rating_invalid(self):
        """Test adding invalid rating to aggregate."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
        )
        
        with pytest.raises(ValueError, match="Rating must be between 1 and 5 stars"):
            aggregate.add_rating(0)
        
        with pytest.raises(ValueError, match="Rating must be between 1 and 5 stars"):
            aggregate.add_rating(6)

    def test_aggregate_below_threshold(self):
        """Test threshold detection for driver review flagging."""
        # Driver with 20 trips and 3.4 average (below 3.5 threshold)
        aggregate_below = RatingAggregate(
            user_id="driver123",
            user_role="driver",
            total_ratings=20,
            one_star_count=2,
            two_star_count=3,
            three_star_count=5,
            four_star_count=5,
            five_star_count=5,
        )
        
        assert aggregate_below.is_below_threshold(threshold=3.5, min_ratings=20)
        
        # Driver with only 10 trips (below minimum)
        aggregate_few = RatingAggregate(
            user_id="driver456",
            user_role="driver",
            total_ratings=10,
            one_star_count=5,
            two_star_count=5,
            three_star_count=0,
            four_star_count=0,
            five_star_count=0,
        )
        
        assert not aggregate_few.is_below_threshold(threshold=3.5, min_ratings=20)
        
        # Driver with good rating
        aggregate_good = RatingAggregate(
            user_id="driver789",
            user_role="driver",
            total_ratings=20,
            one_star_count=0,
            two_star_count=0,
            three_star_count=2,
            four_star_count=8,
            five_star_count=10,
        )
        
        assert not aggregate_good.is_below_threshold(threshold=3.5, min_ratings=20)

    def test_aggregate_rating_distribution(self):
        """Test getting rating distribution."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
            total_ratings=10,
            one_star_count=1,
            two_star_count=2,
            three_star_count=2,
            four_star_count=3,
            five_star_count=2,
        )
        
        distribution = aggregate.get_rating_distribution()
        assert distribution == {
            1: 1,
            2: 2,
            3: 2,
            4: 3,
            5: 2,
        }

    def test_aggregate_positive_percentage(self):
        """Test calculating positive rating percentage."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
            total_ratings=10,
            one_star_count=1,
            two_star_count=1,
            three_star_count=2,
            four_star_count=3,
            five_star_count=3,
        )
        
        # 6 out of 10 are 4-5 stars = 60%
        assert aggregate.get_positive_percentage() == 60.0

    def test_aggregate_negative_percentage(self):
        """Test calculating negative rating percentage."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
            total_ratings=10,
            one_star_count=2,
            two_star_count=1,
            three_star_count=2,
            four_star_count=3,
            five_star_count=2,
        )
        
        # 3 out of 10 are 1-2 stars = 30%
        assert aggregate.get_negative_percentage() == 30.0

    def test_aggregate_empty_percentages(self):
        """Test percentage calculations with no ratings."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
        )
        
        assert aggregate.get_positive_percentage() == 0.0
        assert aggregate.get_negative_percentage() == 0.0

    def test_aggregate_all_star_values(self):
        """Test adding all star values to aggregate."""
        aggregate = RatingAggregate(
            user_id="driver123",
            user_role="driver",
        )
        
        for stars in [1, 2, 3, 4, 5]:
            aggregate.add_rating(stars)
        
        assert aggregate.total_ratings == 5
        assert aggregate.one_star_count == 1
        assert aggregate.two_star_count == 1
        assert aggregate.three_star_count == 1
        assert aggregate.four_star_count == 1
        assert aggregate.five_star_count == 1
        assert aggregate.average_rating == 3.0  # (1+2+3+4+5)/5

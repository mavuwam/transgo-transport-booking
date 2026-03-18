# Rating and Feedback Models

This module provides models for the rating and feedback system, supporting the quality rating requirements (5.1-5.4).

## Models

### Rating

The `Rating` model represents a single rating given by one user to another after a trip.

**Key Features:**
- 5-star scale validation (1-5 stars)
- 24-hour rating window after trip completion
- Supports both customer-to-driver and driver-to-customer ratings
- Optional written feedback
- Automatic window expiry tracking

**Example Usage:**
```python
from datetime import datetime, timedelta
from shared.models.rating import Rating
from shared.models.enums import RatingType

# Create a rating
trip_completed = datetime.utcnow() - timedelta(hours=2)
rating = Rating(
    trip_id="trip123",
    rating_type=RatingType.CUSTOMER_TO_DRIVER,
    rater_id="customer456",
    ratee_id="driver789",
    stars=5,
    feedback="Excellent driver, very professional!",
    trip_completed_at=trip_completed,
)

# Check if rating is positive (4-5 stars)
if rating.is_positive():
    print("Positive rating received!")

# Check if rating window has expired
if rating.is_expired():
    print("Rating window has expired")
```

### Review

The `Review` model provides extended feedback with detailed text content.

**Key Features:**
- Associated with a rating
- Title and content fields
- Public/private visibility control
- Flagging for moderation
- Content validation (non-empty)

**Example Usage:**
```python
from shared.models.rating import Review

review = Review(
    rating_id="rating123",
    trip_id="trip123",
    reviewer_id="customer456",
    reviewee_id="driver789",
    title="Great Experience",
    content="The driver was punctual, friendly, and drove safely. Highly recommend!",
    is_public=True,
)
```

### RatingAggregate

The `RatingAggregate` model calculates and stores aggregated rating statistics for a user.

**Key Features:**
- Automatic average calculation
- Star count distribution (1-5 stars)
- Threshold detection for driver review flagging
- Positive/negative rating percentages
- Incremental rating addition

**Example Usage:**
```python
from shared.models.rating import RatingAggregate

# Create aggregate for a driver
aggregate = RatingAggregate(
    user_id="driver789",
    user_role="driver",
)

# Add ratings incrementally
aggregate.add_rating(5)
aggregate.add_rating(4)
aggregate.add_rating(5)
aggregate.add_rating(3)

print(f"Average rating: {aggregate.average_rating}")  # 4.25
print(f"Total ratings: {aggregate.total_ratings}")    # 4

# Check if driver should be flagged for review
# (below 3.5 stars with at least 20 ratings)
if aggregate.is_below_threshold(threshold=3.5, min_ratings=20):
    print("Driver flagged for review")

# Get rating distribution
distribution = aggregate.get_rating_distribution()
print(f"5-star ratings: {distribution[5]}")

# Get positive rating percentage (4-5 stars)
positive_pct = aggregate.get_positive_percentage()
print(f"Positive ratings: {positive_pct}%")
```

## Requirements Mapping

### Requirement 5.1: Rating Prompt
- `Rating.trip_completed_at`: Tracks when trip was completed
- `Rating.rating_window_expires_at`: 24-hour window for rating submission
- `Rating.is_within_window`: Validates rating is within window

### Requirement 5.2: 5-Star Scale
- `Rating.stars`: Field with validation (ge=1, le=5)
- `Rating.feedback`: Optional written feedback field

### Requirement 5.3: Driver Rating Customer
- `Rating.rating_type`: Supports both `CUSTOMER_TO_DRIVER` and `DRIVER_TO_CUSTOMER`
- `Rating.rater_id` and `Rating.ratee_id`: Track who rated whom

### Requirement 5.4: Average Rating Display
- `RatingAggregate.average_rating`: Calculated average
- `RatingAggregate.total_ratings`: Total count
- `RatingAggregate.get_rating_distribution()`: Star count breakdown

### Requirement 5.5: Driver Flagging
- `RatingAggregate.is_below_threshold()`: Checks if driver is below 3.5 stars over 20 trips

### Requirement 5.6: Rating Display Before Booking
- `RatingAggregate`: Provides all rating statistics for display

## Validation Rules

### Rating Validation
1. Stars must be between 1 and 5 (inclusive)
2. User cannot rate themselves
3. Rating window is 24 hours after trip completion
4. Both rater_id and ratee_id must be provided

### Review Validation
1. Content cannot be empty or only whitespace
2. Content is automatically trimmed
3. Title is optional but limited to 100 characters
4. Content limited to 1000 characters

### RatingAggregate Validation
1. Star counts must sum to total_ratings
2. Average is automatically calculated from star counts
3. Average is None when total_ratings is 0
4. Average is rounded to 2 decimal places

## Integration with User Models

The rating system integrates with the Driver model:

```python
from shared.models.user import Driver

# Driver model has rating fields
driver = Driver(...)
driver.average_rating = 4.5  # Updated from RatingAggregate
driver.total_trips = 25

# Check if driver should be flagged
if driver.is_flagged_for_review():
    print("Driver needs review")
```

## Database Considerations

When implementing the rating service:

1. **Rating Storage**: Store individual ratings with trip_id for audit trail
2. **Aggregate Updates**: Update RatingAggregate after each new rating
3. **Indexing**: Index on ratee_id for fast aggregate lookups
4. **Retention**: Keep ratings for compliance (7 years per Requirement 7.5)

## Testing

Comprehensive unit tests are provided in `tests/test_rating_models.py`:
- Rating scale validation (1-5 stars)
- Rating window enforcement (24 hours)
- Self-rating prevention
- Aggregate calculation accuracy
- Threshold detection for driver flagging
- Review content validation

Run tests:
```bash
pytest tests/test_rating_models.py -v
```

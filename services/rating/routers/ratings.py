"""Rating submission and retrieval endpoints.

Requirements: 5.1, 5.2, 5.3, 5.4, 5.6
"""

import uuid
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import RatingDB, RatingAggregateDB
from ..schemas import (
    RatingSubmitRequest,
    RatingResponse,
    RatingAggregateResponse,
    AggregationRunResponse,
    DriverRatingPreview,
)

logger = get_logger(__name__)
router = APIRouter()

RATING_WINDOW_HOURS = 24
FLAGGING_THRESHOLD = 3.5
FLAGGING_MIN_TRIPS = 20


def _rating_to_response(r: RatingDB) -> RatingResponse:
    return RatingResponse(
        id=r.id,
        trip_id=r.trip_id,
        rating_type=r.rating_type,
        rater_id=r.rater_id,
        ratee_id=r.ratee_id,
        stars=r.stars,
        feedback=r.feedback,
        trip_completed_at=r.trip_completed_at,
        rating_window_expires_at=r.rating_window_expires_at,
        created_at=r.created_at,
    )


def _aggregate_to_response(a: RatingAggregateDB) -> RatingAggregateResponse:
    distribution = {
        1: a.one_star_count,
        2: a.two_star_count,
        3: a.three_star_count,
        4: a.four_star_count,
        5: a.five_star_count,
    }
    total = a.total_ratings or 0
    positive = (a.four_star_count + a.five_star_count)
    negative = (a.one_star_count + a.two_star_count)
    return RatingAggregateResponse(
        user_id=a.user_id,
        user_role=a.user_role,
        total_ratings=total,
        average_rating=a.average_rating,
        rating_distribution=distribution,
        positive_percentage=round((positive / total) * 100, 2) if total > 0 else 0.0,
        negative_percentage=round((negative / total) * 100, 2) if total > 0 else 0.0,
        is_flagged=a.is_flagged,
        last_updated=a.last_updated,
    )


async def _emit_rating_event(event_type: str, rating_id: str, data: dict) -> None:
    """Emit a rating event via the event bus."""
    try:
        from shared.events.kafka_bus import get_event_bus
        from shared.events.base import Event

        bus = get_event_bus()
        event = Event(
            event_type=event_type,
            source_service="rating",
            data={"rating_id": rating_id, **data},
        )
        await bus.publish("rating.events", event)
        logger.info("Emitted rating event", event_type=event_type, rating_id=rating_id)
    except Exception as exc:
        logger.warning("Failed to emit rating event", error=str(exc))


@router.post("/submit", response_model=RatingResponse, status_code=status.HTTP_201_CREATED)
async def submit_rating(
    request: RatingSubmitRequest,
    db: AsyncSession = Depends(get_db),
):
    """Submit a rating for a completed trip.

    Enforces:
    - 5-star scale (1-5) via schema validation
    - 24-hour rating window after trip completion
    - No duplicate ratings (same rater for same trip and rating type)
    - Rater cannot rate themselves
    """
    # Validate rater != ratee
    if request.rater_id == request.ratee_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User cannot rate themselves",
        )

    # Calculate rating window
    window_expires = request.trip_completed_at + timedelta(hours=RATING_WINDOW_HOURS)
    now = datetime.utcnow()

    # Enforce 24-hour rating window
    if now > window_expires:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating window has expired. Ratings must be submitted within 24 hours of trip completion.",
        )

    # Check for duplicate rating
    existing = await db.execute(
        select(RatingDB).where(
            RatingDB.trip_id == request.trip_id,
            RatingDB.rater_id == request.rater_id,
            RatingDB.rating_type == request.rating_type.value,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rating already submitted for this trip",
        )

    rating_id = str(uuid.uuid4())
    rating = RatingDB(
        id=rating_id,
        trip_id=request.trip_id,
        rating_type=request.rating_type.value,
        rater_id=request.rater_id,
        ratee_id=request.ratee_id,
        stars=request.stars,
        feedback=request.feedback,
        trip_completed_at=request.trip_completed_at,
        rating_window_expires_at=window_expires,
        created_at=now,
        updated_at=now,
    )
    db.add(rating)
    await db.flush()

    # Update aggregate inline
    await _update_aggregate(db, request.ratee_id, request.stars)

    logger.info(
        "Rating submitted",
        rating_id=rating_id,
        trip_id=request.trip_id,
        stars=request.stars,
    )

    # Emit event for AI analysis
    await _emit_rating_event(
        "rating.submitted",
        rating_id,
        {
            "trip_id": request.trip_id,
            "rating_type": request.rating_type.value,
            "rater_id": request.rater_id,
            "ratee_id": request.ratee_id,
            "stars": request.stars,
        },
    )

    return _rating_to_response(rating)


async def _update_aggregate(db: AsyncSession, user_id: str, stars: int) -> None:
    """Update the rating aggregate for a user after a new rating."""
    result = await db.execute(
        select(RatingAggregateDB).where(RatingAggregateDB.user_id == user_id)
    )
    agg = result.scalar_one_or_none()

    if agg is None:
        # Determine role from ratings received
        agg = RatingAggregateDB(
            user_id=user_id,
            user_role="driver",  # default; updated by aggregation job
            total_ratings=0,
            average_rating=None,
            one_star_count=0,
            two_star_count=0,
            three_star_count=0,
            four_star_count=0,
            five_star_count=0,
            is_flagged=False,
            last_updated=datetime.utcnow(),
        )
        db.add(agg)

    # Increment star count
    if stars == 1:
        agg.one_star_count += 1
    elif stars == 2:
        agg.two_star_count += 1
    elif stars == 3:
        agg.three_star_count += 1
    elif stars == 4:
        agg.four_star_count += 1
    elif stars == 5:
        agg.five_star_count += 1

    agg.total_ratings += 1

    # Recalculate average
    total_stars = (
        1 * agg.one_star_count
        + 2 * agg.two_star_count
        + 3 * agg.three_star_count
        + 4 * agg.four_star_count
        + 5 * agg.five_star_count
    )
    agg.average_rating = round(total_stars / agg.total_ratings, 2)
    agg.last_updated = datetime.utcnow()

    # Auto-flag check for drivers
    if (
        agg.user_role == "driver"
        and agg.total_ratings >= FLAGGING_MIN_TRIPS
        and agg.average_rating < FLAGGING_THRESHOLD
        and not agg.is_flagged
    ):
        agg.is_flagged = True
        agg.flagged_at = datetime.utcnow()
        logger.warning(
            "Driver auto-flagged for low rating",
            user_id=user_id,
            average_rating=agg.average_rating,
            total_ratings=agg.total_ratings,
        )

    await db.flush()


@router.get("/{user_id}", response_model=RatingAggregateResponse)
async def get_user_ratings(
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get aggregated rating statistics for a user."""
    result = await db.execute(
        select(RatingAggregateDB).where(RatingAggregateDB.user_id == user_id)
    )
    agg = result.scalar_one_or_none()
    if not agg:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No ratings found for user {user_id}",
        )
    return _aggregate_to_response(agg)


@router.get("/{user_id}/history", response_model=List[RatingResponse])
async def get_rating_history(
    user_id: str,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """Get individual rating history for a user (as ratee)."""
    result = await db.execute(
        select(RatingDB)
        .where(RatingDB.ratee_id == user_id)
        .order_by(RatingDB.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    ratings = result.scalars().all()
    return [_rating_to_response(r) for r in ratings]


@router.post("/aggregate", response_model=AggregationRunResponse)
async def run_aggregation(
    db: AsyncSession = Depends(get_db),
):
    """Scheduled job: recalculate all rating aggregates from individual ratings."""
    # Get all unique ratee_ids
    result = await db.execute(
        select(RatingDB.ratee_id).distinct()
    )
    user_ids = [row[0] for row in result.all()]

    updated = 0
    for user_id in user_ids:
        # Calculate from scratch
        ratings_result = await db.execute(
            select(RatingDB).where(RatingDB.ratee_id == user_id)
        )
        ratings = ratings_result.scalars().all()
        if not ratings:
            continue

        counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for r in ratings:
            counts[r.stars] += 1

        total = len(ratings)
        total_stars = sum(star * count for star, count in counts.items())
        avg = round(total_stars / total, 2)

        # Determine role from rating_type
        first_rating_type = ratings[0].rating_type
        role = "driver" if first_rating_type == "customer_to_driver" else "customer"

        # Upsert aggregate
        agg_result = await db.execute(
            select(RatingAggregateDB).where(RatingAggregateDB.user_id == user_id)
        )
        agg = agg_result.scalar_one_or_none()

        if agg is None:
            agg = RatingAggregateDB(
                user_id=user_id,
                user_role=role,
            )
            db.add(agg)

        agg.user_role = role
        agg.total_ratings = total
        agg.average_rating = avg
        agg.one_star_count = counts[1]
        agg.two_star_count = counts[2]
        agg.three_star_count = counts[3]
        agg.four_star_count = counts[4]
        agg.five_star_count = counts[5]
        agg.last_updated = datetime.utcnow()
        updated += 1

    await db.flush()
    return AggregationRunResponse(users_updated=updated)


@router.get("/driver-preview/{driver_id}", response_model=DriverRatingPreview)
async def get_driver_rating_preview(
    driver_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get a driver's rating preview for booking flow integration.

    Shows rating info before booking confirmation.
    """
    result = await db.execute(
        select(RatingAggregateDB).where(RatingAggregateDB.user_id == driver_id)
    )
    agg = result.scalar_one_or_none()
    if not agg:
        return DriverRatingPreview(
            driver_id=driver_id,
            average_rating=None,
            total_ratings=0,
            is_flagged=False,
        )
    return DriverRatingPreview(
        driver_id=driver_id,
        average_rating=agg.average_rating,
        total_ratings=agg.total_ratings,
        is_flagged=agg.is_flagged,
    )

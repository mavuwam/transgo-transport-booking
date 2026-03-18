"""Rating-based quality monitoring endpoints.

Requirements: 5.5
"""

from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import RatingAggregateDB
from ..schemas import FlaggedDriverResponse, MonitoringRunResponse

logger = get_logger(__name__)
router = APIRouter()

FLAGGING_THRESHOLD = 3.5
FLAGGING_MIN_TRIPS = 20


async def _emit_admin_notification(event_type: str, data: dict) -> None:
    """Emit an admin notification event."""
    try:
        from shared.events.kafka_bus import get_event_bus
        from shared.events.base import Event

        bus = get_event_bus()
        event = Event(
            event_type=event_type,
            source_service="rating",
            data=data,
        )
        await bus.publish("rating.admin_notifications", event)
        logger.info("Emitted admin notification", event_type=event_type)
    except Exception as exc:
        logger.warning("Failed to emit admin notification", error=str(exc))


@router.post("/run", response_model=MonitoringRunResponse)
async def run_quality_monitoring(
    db: AsyncSession = Depends(get_db),
):
    """Scheduled job: check all driver aggregates and flag/unflag as needed.

    Flags drivers with average rating below 3.5 over 20+ trips.
    Unflags drivers who have improved above the threshold.
    """
    result = await db.execute(
        select(RatingAggregateDB).where(RatingAggregateDB.user_role == "driver")
    )
    drivers = result.scalars().all()

    newly_flagged = []
    unflagged = []

    for driver in drivers:
        should_be_flagged = (
            driver.total_ratings >= FLAGGING_MIN_TRIPS
            and driver.average_rating is not None
            and driver.average_rating < FLAGGING_THRESHOLD
        )

        if should_be_flagged and not driver.is_flagged:
            driver.is_flagged = True
            driver.flagged_at = datetime.utcnow()
            newly_flagged.append(driver)
            logger.warning(
                "Driver flagged for low rating",
                user_id=driver.user_id,
                average_rating=driver.average_rating,
                total_ratings=driver.total_ratings,
            )
        elif not should_be_flagged and driver.is_flagged:
            driver.is_flagged = False
            driver.flagged_at = None
            unflagged.append(driver)
            logger.info(
                "Driver unflagged - rating improved",
                user_id=driver.user_id,
                average_rating=driver.average_rating,
            )

    await db.flush()

    # Emit admin notifications for newly flagged drivers
    for driver in newly_flagged:
        await _emit_admin_notification(
            "driver.flagged",
            {
                "driver_id": driver.user_id,
                "average_rating": driver.average_rating,
                "total_ratings": driver.total_ratings,
            },
        )

    flagged_result = await db.execute(
        select(RatingAggregateDB).where(
            RatingAggregateDB.user_role == "driver",
            RatingAggregateDB.is_flagged == True,
        )
    )
    all_flagged = flagged_result.scalars().all()

    return MonitoringRunResponse(
        checked_count=len(drivers),
        newly_flagged_count=len(newly_flagged),
        unflagged_count=len(unflagged),
        flagged_drivers=[
            FlaggedDriverResponse(
                user_id=d.user_id,
                average_rating=d.average_rating,
                total_ratings=d.total_ratings,
                is_flagged=d.is_flagged,
                flagged_at=d.flagged_at,
            )
            for d in all_flagged
        ],
    )


@router.get("/flagged", response_model=List[FlaggedDriverResponse])
async def get_flagged_drivers(
    db: AsyncSession = Depends(get_db),
):
    """Get all currently flagged driver accounts."""
    result = await db.execute(
        select(RatingAggregateDB).where(
            RatingAggregateDB.user_role == "driver",
            RatingAggregateDB.is_flagged == True,
        )
    )
    flagged = result.scalars().all()
    return [
        FlaggedDriverResponse(
            user_id=d.user_id,
            average_rating=d.average_rating,
            total_ratings=d.total_ratings,
            is_flagged=d.is_flagged,
            flagged_at=d.flagged_at,
        )
        for d in flagged
    ]

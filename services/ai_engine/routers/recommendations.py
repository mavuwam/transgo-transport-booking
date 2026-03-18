"""User preference learning and recommendation endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import UserPreferenceDB
from ..schemas import UserRecommendationResponse

router = APIRouter()
logger = get_logger(__name__)


@router.get("/recommendations/{user_id}", response_model=UserRecommendationResponse)
async def get_recommendations(user_id: str, db: AsyncSession = Depends(get_db)):
    """Get personalized recommendations for a user based on booking history."""
    result = await db.execute(
        select(UserPreferenceDB).where(UserPreferenceDB.user_id == user_id)
    )
    pref = result.scalar_one_or_none()

    if not pref:
        # Return default recommendations for new users
        return UserRecommendationResponse(
            user_id=user_id,
            preferred_vehicle=None,
            preferred_payment=None,
            frequent_destinations=[],
            suggested_vehicle="standard",
            total_trips_analyzed=0,
        )

    destinations = pref.frequent_destinations if isinstance(pref.frequent_destinations, list) else []

    return UserRecommendationResponse(
        user_id=user_id,
        preferred_vehicle=pref.preferred_vehicle,
        preferred_payment=pref.preferred_payment,
        frequent_destinations=destinations,
        suggested_vehicle=pref.preferred_vehicle or "standard",
        total_trips_analyzed=pref.total_trips_analyzed,
    )


@router.post("/learn-preferences/{user_id}")
async def learn_preferences(
    user_id: str,
    vehicle_type: str = "standard",
    payment_method: str = "card",
    destination: str = None,
    db: AsyncSession = Depends(get_db),
):
    """Update user preferences from a completed trip (called by booking service)."""
    result = await db.execute(
        select(UserPreferenceDB).where(UserPreferenceDB.user_id == user_id)
    )
    pref = result.scalar_one_or_none()

    now = datetime.utcnow()

    if not pref:
        destinations = [destination] if destination else []
        pref = UserPreferenceDB(
            id=str(uuid.uuid4()),
            user_id=user_id,
            preferred_vehicle=vehicle_type,
            preferred_payment=payment_method,
            frequent_destinations=destinations,
            total_trips_analyzed=1,
            last_updated=now,
        )
        db.add(pref)
    else:
        pref.preferred_vehicle = vehicle_type
        pref.preferred_payment = payment_method
        pref.total_trips_analyzed += 1
        if destination:
            dests = pref.frequent_destinations if isinstance(pref.frequent_destinations, list) else []
            if destination not in dests:
                dests.append(destination)
                if len(dests) > 10:
                    dests = dests[-10:]
            pref.frequent_destinations = dests
        pref.last_updated = now

    await db.flush()

    logger.info("Preferences updated", user_id=user_id, trips=pref.total_trips_analyzed)
    return {"status": "updated", "user_id": user_id, "total_trips_analyzed": pref.total_trips_analyzed}

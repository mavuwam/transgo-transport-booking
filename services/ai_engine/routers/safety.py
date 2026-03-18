"""Fraud detection, safety scoring, and content monitoring endpoints."""

import uuid
import random
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import FraudAlertDB, SafetyScoreDB
from ..schemas import (
    FraudCheckRequest,
    FraudCheckResponse,
    SafetyScoreResponse,
)

router = APIRouter()
logger = get_logger(__name__)

# Simple keyword-based content filter
INAPPROPRIATE_KEYWORDS = {"threat", "harass", "abuse", "violence", "hate"}


@router.post("/fraud-check", response_model=FraudCheckResponse)
async def check_fraud(
    request: FraudCheckRequest,
    db: AsyncSession = Depends(get_db),
):
    """Check for fraudulent or suspicious activity."""
    risk_score = 0.0
    reasons = []

    # Simulated fraud detection logic
    metadata = request.metadata

    if request.action_type == "payment":
        if metadata.get("amount", 0) > 500:
            risk_score += 0.3
            reasons.append("High payment amount")
        if metadata.get("failed_attempts", 0) > 2:
            risk_score += 0.4
            reasons.append("Multiple failed payment attempts")

    elif request.action_type == "login":
        if metadata.get("new_device", False):
            risk_score += 0.2
            reasons.append("Login from new device")
        if metadata.get("different_country", False):
            risk_score += 0.3
            reasons.append("Login from different country")

    elif request.action_type == "booking":
        if metadata.get("rapid_bookings", 0) > 5:
            risk_score += 0.4
            reasons.append("Unusually rapid booking pattern")

    elif request.action_type == "location":
        if metadata.get("impossible_speed", False):
            risk_score += 0.5
            reasons.append("Impossible travel speed detected")

    risk_score = min(1.0, round(risk_score, 2))
    is_suspicious = risk_score >= 0.5

    alert_id = None
    if is_suspicious:
        alert_id = str(uuid.uuid4())
        alert = FraudAlertDB(
            id=alert_id,
            user_id=request.user_id,
            alert_type=request.action_type,
            severity="high" if risk_score >= 0.7 else "medium",
            description="; ".join(reasons),
            trip_id=request.trip_id,
            created_at=datetime.utcnow(),
        )
        db.add(alert)
        await db.flush()
        logger.warning("Fraud alert created", alert_id=alert_id, user_id=request.user_id, risk=risk_score)

    return FraudCheckResponse(
        is_suspicious=is_suspicious,
        risk_score=risk_score,
        alert_id=alert_id,
        reasons=reasons,
    )


@router.get("/safety-score/{driver_id}", response_model=SafetyScoreResponse)
async def get_safety_score(driver_id: str, db: AsyncSession = Depends(get_db)):
    """Get driver safety score from dashcam analysis."""
    result = await db.execute(
        select(SafetyScoreDB).where(SafetyScoreDB.driver_id == driver_id)
    )
    score = result.scalar_one_or_none()

    if not score:
        # Return default score for new drivers
        return SafetyScoreResponse(
            driver_id=driver_id,
            overall_score=100.0,
            harsh_braking_count=0,
            rapid_acceleration_count=0,
            speeding_count=0,
            distraction_count=0,
            trips_analyzed=0,
            coaching_recommendations=["Complete more trips to build your safety profile"],
        )

    recommendations = score.coaching_recommendations if isinstance(score.coaching_recommendations, list) else []

    return SafetyScoreResponse(
        driver_id=driver_id,
        overall_score=score.overall_score,
        harsh_braking_count=score.harsh_braking_count,
        rapid_acceleration_count=score.rapid_acceleration_count,
        speeding_count=score.speeding_count,
        distraction_count=score.distraction_count,
        trips_analyzed=score.trips_analyzed,
        coaching_recommendations=recommendations,
    )


@router.post("/analyze-content")
async def analyze_content(text: str, context: str = "message"):
    """Analyze text content for inappropriate material (communication monitoring)."""
    text_lower = text.lower()
    flagged_words = [w for w in INAPPROPRIATE_KEYWORDS if w in text_lower]

    is_flagged = len(flagged_words) > 0
    severity = "high" if len(flagged_words) > 2 else "medium" if flagged_words else "none"

    return {
        "is_flagged": is_flagged,
        "severity": severity,
        "flagged_terms_count": len(flagged_words),
        "context": context,
        "recommendation": "Review required" if is_flagged else "Content acceptable",
    }


@router.post("/analyze-ratings/{user_id}")
async def analyze_rating_patterns(user_id: str):
    """Analyze rating patterns and identify improvement opportunities."""
    # Simulated analysis
    return {
        "user_id": user_id,
        "trend": "stable",
        "avg_rating_30d": 4.2,
        "avg_rating_90d": 4.1,
        "improvement_areas": ["punctuality", "vehicle_cleanliness"],
        "positive_feedback_themes": ["friendly", "safe_driving"],
        "recommendation": "Focus on vehicle cleanliness to improve ratings",
    }

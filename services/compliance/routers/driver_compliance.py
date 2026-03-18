"""Driver working hours, insurance verification, and age restriction endpoints."""

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import DriverWorkingHoursDB, InsuranceRecordDB, JurisdictionRuleDB
from ..schemas import (
    WorkingHoursResponse,
    WorkingHoursUpdateRequest,
    InsuranceCheckResponse,
    InsuranceUpdateRequest,
    AgeVerificationRequest,
    AgeVerificationResponse,
)

router = APIRouter()
logger = get_logger(__name__)

# Default max hours by jurisdiction
DEFAULT_MAX_HOURS = {
    "US": 12.0, "EU": 10.0, "UK": 10.0, "JP": 13.0, "BR": 10.0, "AU": 12.0,
}


@router.get("/working-hours/{driver_id}", response_model=WorkingHoursResponse)
async def get_working_hours(
    driver_id: str,
    date: str = None,
    jurisdiction: str = "US",
    db: AsyncSession = Depends(get_db),
):
    """Get driver working hours for a date."""
    if not date:
        date = datetime.utcnow().strftime("%Y-%m-%d")

    result = await db.execute(
        select(DriverWorkingHoursDB).where(
            DriverWorkingHoursDB.driver_id == driver_id,
            DriverWorkingHoursDB.date == date,
        )
    )
    record = result.scalar_one_or_none()

    max_hours = DEFAULT_MAX_HOURS.get(jurisdiction, 12.0)

    if not record:
        return WorkingHoursResponse(
            driver_id=driver_id,
            date=date,
            hours_worked=0.0,
            max_hours_allowed=max_hours,
            hours_remaining=max_hours,
            is_blocked=False,
            jurisdiction=jurisdiction,
        )

    return WorkingHoursResponse(
        driver_id=driver_id,
        date=record.date,
        hours_worked=record.hours_worked,
        max_hours_allowed=record.max_hours_allowed,
        hours_remaining=max(0, record.max_hours_allowed - record.hours_worked),
        is_blocked=record.is_blocked,
        jurisdiction=record.jurisdiction,
    )


@router.post("/working-hours/update", response_model=WorkingHoursResponse)
async def update_working_hours(
    request: WorkingHoursUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Update driver working hours (called after trip completion)."""
    date = datetime.utcnow().strftime("%Y-%m-%d")
    max_hours = DEFAULT_MAX_HOURS.get(request.jurisdiction, 12.0)

    result = await db.execute(
        select(DriverWorkingHoursDB).where(
            DriverWorkingHoursDB.driver_id == request.driver_id,
            DriverWorkingHoursDB.date == date,
        )
    )
    record = result.scalar_one_or_none()

    if not record:
        record = DriverWorkingHoursDB(
            id=str(uuid.uuid4()),
            driver_id=request.driver_id,
            date=date,
            hours_worked=request.hours_to_add,
            jurisdiction=request.jurisdiction,
            max_hours_allowed=max_hours,
            updated_at=datetime.utcnow(),
        )
        db.add(record)
    else:
        record.hours_worked += request.hours_to_add
        record.updated_at = datetime.utcnow()

    # Block if limit reached
    if record.hours_worked >= max_hours:
        record.is_blocked = True
        record.blocked_at = datetime.utcnow()
        logger.warning("Driver blocked - hours limit reached", driver_id=request.driver_id, hours=record.hours_worked)

    await db.flush()
    await db.refresh(record)

    return WorkingHoursResponse(
        driver_id=record.driver_id,
        date=record.date,
        hours_worked=record.hours_worked,
        max_hours_allowed=record.max_hours_allowed,
        hours_remaining=max(0, record.max_hours_allowed - record.hours_worked),
        is_blocked=record.is_blocked,
        jurisdiction=record.jurisdiction,
    )


@router.get("/insurance/{driver_id}", response_model=InsuranceCheckResponse)
async def check_insurance(driver_id: str, db: AsyncSession = Depends(get_db)):
    """Check driver insurance validity."""
    result = await db.execute(
        select(InsuranceRecordDB).where(InsuranceRecordDB.driver_id == driver_id)
    )
    record = result.scalar_one_or_none()

    if not record:
        return InsuranceCheckResponse(
            driver_id=driver_id,
            is_valid=False,
            is_blocked=True,
            reminder_sent=False,
        )

    now = datetime.utcnow()
    days_until = (record.expires_at - now).days
    is_expired = days_until < 0

    # Auto-block if expired
    if is_expired and not record.is_blocked:
        record.is_blocked = True
        record.is_valid = False
        record.updated_at = now
        await db.flush()

    # Send reminder 30 days before
    should_remind = 0 < days_until <= 30 and not record.reminder_sent

    return InsuranceCheckResponse(
        driver_id=driver_id,
        is_valid=record.is_valid and not is_expired,
        is_blocked=record.is_blocked,
        expires_at=record.expires_at,
        days_until_expiry=max(0, days_until),
        reminder_sent=record.reminder_sent or should_remind,
    )


@router.post("/insurance/update", response_model=InsuranceCheckResponse)
async def update_insurance(
    request: InsuranceUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Update or create driver insurance record."""
    result = await db.execute(
        select(InsuranceRecordDB).where(InsuranceRecordDB.driver_id == request.driver_id)
    )
    record = result.scalar_one_or_none()

    now = datetime.utcnow()

    if not record:
        record = InsuranceRecordDB(
            id=str(uuid.uuid4()),
            driver_id=request.driver_id,
            policy_number=request.policy_number,
            provider=request.provider,
            expires_at=request.expires_at,
            is_valid=True,
            is_blocked=False,
            updated_at=now,
        )
        db.add(record)
    else:
        record.policy_number = request.policy_number
        record.provider = request.provider
        record.expires_at = request.expires_at
        record.is_valid = True
        record.is_blocked = False
        record.reminder_sent = False
        record.updated_at = now

    await db.flush()
    await db.refresh(record)

    days_until = (record.expires_at - now).days

    return InsuranceCheckResponse(
        driver_id=record.driver_id,
        is_valid=record.is_valid,
        is_blocked=record.is_blocked,
        expires_at=record.expires_at,
        days_until_expiry=max(0, days_until),
        reminder_sent=record.reminder_sent,
    )


@router.post("/verify-age", response_model=AgeVerificationResponse)
async def verify_age(request: AgeVerificationRequest):
    """Verify user meets minimum age requirements."""
    try:
        dob = datetime.strptime(request.date_of_birth, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

    today = datetime.utcnow()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    min_age = 18 if request.role == "customer" else 21

    return AgeVerificationResponse(
        is_eligible=age >= min_age,
        age=age,
        minimum_age=min_age,
        role=request.role,
    )

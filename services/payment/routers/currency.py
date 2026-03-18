"""Currency detection and management endpoints."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.payment import SUPPORTED_CURRENCIES
from shared.utils.logging import get_logger

from ..models import CurrencyZoneDB
from ..payment_utils import detect_currency, exchange_rate_cache
from ..schemas import (
    CurrencyDetectRequest,
    CurrencyZoneResponse,
    CurrencyZoneSwitchRequest,
    ExchangeRateListResponse,
    ExchangeRateResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.post("/detect-currency", response_model=CurrencyZoneResponse)
async def detect_user_currency(
    request: CurrencyDetectRequest,
    db: AsyncSession = Depends(get_db),
):
    """Detect currency zone based on country code (Requirement 3.1)."""
    currency_code, currency_name, currency_symbol = detect_currency(request.country_code)

    # Upsert currency zone for user
    result = await db.execute(
        select(CurrencyZoneDB).where(CurrencyZoneDB.user_id == request.user_id)
    )
    zone = result.scalar_one_or_none()

    if zone:
        zone.country_code = request.country_code
        zone.currency_code = currency_code
        zone.is_traveler_override = False
        zone.updated_at = datetime.utcnow()
    else:
        zone = CurrencyZoneDB(
            user_id=request.user_id,
            country_code=request.country_code,
            currency_code=currency_code,
        )
        db.add(zone)

    await db.flush()

    logger.info(
        "Currency detected",
        user_id=request.user_id,
        country=request.country_code,
        currency=currency_code,
    )

    return CurrencyZoneResponse(
        user_id=request.user_id,
        country_code=request.country_code,
        currency_code=currency_code,
        currency_name=currency_name,
        currency_symbol=currency_symbol,
    )


@router.post("/switch-currency", response_model=CurrencyZoneResponse)
async def switch_currency_zone(
    request: CurrencyZoneSwitchRequest,
    db: AsyncSession = Depends(get_db),
):
    """Switch currency zone for travelers (Requirement 3.6)."""
    currency_code, currency_name, currency_symbol = detect_currency(request.new_country_code)

    result = await db.execute(
        select(CurrencyZoneDB).where(CurrencyZoneDB.user_id == request.user_id)
    )
    zone = result.scalar_one_or_none()

    if not zone:
        raise HTTPException(status_code=404, detail="User currency zone not found. Detect currency first.")

    zone.country_code = request.new_country_code
    zone.currency_code = currency_code
    zone.is_traveler_override = True
    zone.updated_at = datetime.utcnow()
    await db.flush()

    logger.info(
        "Currency zone switched",
        user_id=request.user_id,
        new_country=request.new_country_code,
        new_currency=currency_code,
    )

    return CurrencyZoneResponse(
        user_id=request.user_id,
        country_code=request.new_country_code,
        currency_code=currency_code,
        currency_name=currency_name,
        currency_symbol=currency_symbol,
    )


@router.get("/user-currency/{user_id}", response_model=CurrencyZoneResponse)
async def get_user_currency(
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get user's current currency zone."""
    result = await db.execute(
        select(CurrencyZoneDB).where(CurrencyZoneDB.user_id == user_id)
    )
    zone = result.scalar_one_or_none()

    if not zone:
        raise HTTPException(status_code=404, detail="User currency zone not found")

    currency_code, currency_name, currency_symbol = detect_currency(zone.country_code)

    return CurrencyZoneResponse(
        user_id=user_id,
        country_code=zone.country_code,
        currency_code=zone.currency_code,
        currency_name=currency_name,
        currency_symbol=currency_symbol,
    )


@router.get("/exchange-rates", response_model=ExchangeRateListResponse)
async def get_exchange_rates():
    """Get current exchange rates (Requirement 3.4)."""
    rates = []
    for currency in sorted(SUPPORTED_CURRENCIES):
        if currency == "USD":
            continue
        rate_value = exchange_rate_cache.get_rate("USD", currency)
        rates.append(
            ExchangeRateResponse(
                from_currency="USD",
                to_currency=currency,
                rate=rate_value,
                fetched_at=exchange_rate_cache.fetched_at or datetime.utcnow(),
                is_fresh=exchange_rate_cache.is_fresh,
            )
        )

    return ExchangeRateListResponse(base_currency="USD", rates=rates)

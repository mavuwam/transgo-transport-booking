"""Spending analytics endpoints (Requirement 7.7)."""

from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import TripRecordDB
from ..schemas import (
    MonthlySpending,
    SpendingSummaryResponse,
    YearlySpending,
)

router = APIRouter()
logger = get_logger(__name__)


@router.get("/spending-summary", response_model=SpendingSummaryResponse)
async def get_spending_summary(
    customer_id: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db),
):
    """Get monthly and yearly spending aggregations (Requirement 7.7).

    Currency-aware: aggregates separately per currency.
    """
    result = await db.execute(
        select(TripRecordDB)
        .where(TripRecordDB.customer_id == customer_id)
        .order_by(TripRecordDB.completed_at.asc())
    )
    trips = result.scalars().all()

    # Aggregate by month and currency
    monthly_map: dict[tuple, dict] = defaultdict(lambda: {"total": 0.0, "count": 0})
    yearly_map: dict[tuple, dict] = defaultdict(lambda: {"total": 0.0, "count": 0})
    currency_totals: dict[str, float] = defaultdict(float)

    for t in trips:
        m_key = (t.completed_at.year, t.completed_at.month, t.currency)
        monthly_map[m_key]["total"] += t.total_fare
        monthly_map[m_key]["count"] += 1

        y_key = (t.completed_at.year, t.currency)
        yearly_map[y_key]["total"] += t.total_fare
        yearly_map[y_key]["count"] += 1

        currency_totals[t.currency] += t.total_fare

    monthly = [
        MonthlySpending(
            year=k[0], month=k[1], currency=k[2],
            total_amount=round(v["total"], 2), trip_count=v["count"],
        )
        for k, v in sorted(monthly_map.items())
    ]

    yearly = [
        YearlySpending(
            year=k[0], currency=k[1],
            total_amount=round(v["total"], 2), trip_count=v["count"],
        )
        for k, v in sorted(yearly_map.items())
    ]

    rounded_totals = {c: round(a, 2) for c, a in currency_totals.items()}

    logger.info("Spending summary generated", customer_id=customer_id, trips=len(trips))

    return SpendingSummaryResponse(
        customer_id=customer_id,
        monthly=monthly,
        yearly=yearly,
        total_trips=len(trips),
        total_spent_by_currency=rounded_totals,
    )

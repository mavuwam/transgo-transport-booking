"""Payment history endpoints."""

import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import TransactionDB
from ..schemas import (
    PaymentHistoryResponse,
    TransactionExportResponse,
    TransactionResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.get("/history", response_model=PaymentHistoryResponse)
async def get_payment_history(
    customer_id: str = Query(..., min_length=1),
    status: Optional[str] = Query(None),
    currency: Optional[str] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Get payment history with filtering (Requirements 3.5, 7.4)."""
    query = select(TransactionDB).where(TransactionDB.customer_id == customer_id)
    count_query = select(func.count()).select_from(TransactionDB).where(
        TransactionDB.customer_id == customer_id
    )

    if status:
        query = query.where(TransactionDB.status == status)
        count_query = count_query.where(TransactionDB.status == status)
    if currency:
        query = query.where(TransactionDB.local_currency == currency)
        count_query = count_query.where(TransactionDB.local_currency == currency)
    if date_from:
        query = query.where(TransactionDB.created_at >= date_from)
        count_query = count_query.where(TransactionDB.created_at >= date_from)
    if date_to:
        query = query.where(TransactionDB.created_at <= date_to)
        count_query = count_query.where(TransactionDB.created_at <= date_to)

    # Get total count
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get paginated results
    query = query.order_by(TransactionDB.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    transactions = result.scalars().all()

    return PaymentHistoryResponse(
        transactions=[
            TransactionResponse(
                id=tx.id,
                booking_id=tx.booking_id,
                customer_id=tx.customer_id,
                driver_id=tx.driver_id,
                local_currency=tx.local_currency,
                local_amount=tx.local_amount,
                base_currency=tx.base_currency,
                base_amount=tx.base_amount,
                exchange_rate=tx.exchange_rate,
                payment_method=tx.payment_method,
                payment_gateway=tx.payment_gateway,
                status=tx.status,
                failure_reason=tx.failure_reason,
                created_at=tx.created_at,
                processed_at=tx.processed_at,
            )
            for tx in transactions
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/export", response_model=TransactionExportResponse)
async def export_transactions(
    customer_id: str = Query(..., min_length=1),
    format: str = Query("csv", pattern=r"^(csv)$"),
    db: AsyncSession = Depends(get_db),
):
    """Export transaction history as CSV (Requirement 7.4)."""
    result = await db.execute(
        select(TransactionDB)
        .where(TransactionDB.customer_id == customer_id)
        .order_by(TransactionDB.created_at.desc())
    )
    transactions = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Transaction ID", "Booking ID", "Status",
        "Local Currency", "Local Amount",
        "Base Currency", "Base Amount",
        "Exchange Rate", "Payment Method", "Gateway", "Date",
    ])
    for tx in transactions:
        writer.writerow([
            tx.id, tx.booking_id, tx.status,
            tx.local_currency, tx.local_amount,
            tx.base_currency, tx.base_amount,
            tx.exchange_rate, tx.payment_method, tx.payment_gateway,
            tx.created_at.isoformat() if tx.created_at else "",
        ])

    return TransactionExportResponse(
        format="csv",
        data=output.getvalue(),
        record_count=len(transactions),
    )

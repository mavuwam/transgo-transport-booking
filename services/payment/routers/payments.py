"""Payment processing endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.payment import SUPPORTED_CURRENCIES
from shared.utils.logging import get_logger

from ..models import TransactionDB
from ..payment_utils import exchange_rate_cache, get_payment_gateway
from ..schemas import PaymentProcessRequest, PaymentProcessResponse

router = APIRouter()
logger = get_logger(__name__)


@router.post("/process", response_model=PaymentProcessResponse)
async def process_payment(
    request: PaymentProcessRequest,
    db: AsyncSession = Depends(get_db),
):
    """Process a payment with multi-currency support (Requirements 3.3, 3.5, 10.9)."""
    # Validate currency
    if request.local_currency not in SUPPORTED_CURRENCIES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported currency: {request.local_currency}",
        )

    # Check idempotency
    if request.idempotency_key:
        result = await db.execute(
            select(TransactionDB).where(
                TransactionDB.booking_id == request.booking_id,
                TransactionDB.customer_id == request.customer_id,
                TransactionDB.status.in_(["pending", "completed"]),
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            return _transaction_to_response(existing)

    # Calculate base (USD) amount using exchange rates
    exchange_rate = exchange_rate_cache.get_rate(request.local_currency, "USD")
    base_amount = round(request.local_amount * exchange_rate, 2)
    rate_timestamp = exchange_rate_cache.fetched_at or datetime.utcnow()

    # PCI DSS: Use tokenized card info only
    card_token = None
    card_last_four = None
    if request.card_info:
        card_token = request.card_info.card_token
        card_last_four = request.card_info.card_last_four

    # Process through payment gateway
    gateway = get_payment_gateway(request.payment_gateway)
    gateway_result = await gateway.charge(
        amount=request.local_amount,
        currency=request.local_currency,
        card_token=card_token or "wallet_default",
        idempotency_key=request.idempotency_key,
    )

    # Create transaction record with dual currency storage
    transaction_id = str(uuid.uuid4())
    now = datetime.utcnow()

    status = "completed" if gateway_result.success else "failed"
    failure_reason = gateway_result.error_message if not gateway_result.success else None

    transaction = TransactionDB(
        id=transaction_id,
        booking_id=request.booking_id,
        customer_id=request.customer_id,
        driver_id=request.driver_id,
        local_currency=request.local_currency,
        local_amount=request.local_amount,
        base_currency="USD",
        base_amount=base_amount,
        exchange_rate=exchange_rate,
        exchange_rate_timestamp=rate_timestamp,
        payment_method=request.payment_method,
        payment_gateway=request.payment_gateway,
        gateway_transaction_id=gateway_result.gateway_transaction_id,
        card_token=card_token,
        card_last_four=card_last_four,
        status=status,
        failure_reason=failure_reason,
        created_at=now,
        updated_at=now,
        processed_at=now,
    )
    db.add(transaction)
    await db.flush()

    logger.info(
        "Payment processed",
        transaction_id=transaction_id,
        booking_id=request.booking_id,
        status=status,
        local_amount=request.local_amount,
        local_currency=request.local_currency,
        base_amount=base_amount,
    )

    return _transaction_to_response(transaction)


def _transaction_to_response(tx: TransactionDB) -> PaymentProcessResponse:
    """Convert a TransactionDB to PaymentProcessResponse."""
    return PaymentProcessResponse(
        transaction_id=tx.id,
        booking_id=tx.booking_id,
        status=tx.status,
        local_currency=tx.local_currency,
        local_amount=tx.local_amount,
        base_currency=tx.base_currency,
        base_amount=tx.base_amount,
        exchange_rate=tx.exchange_rate,
        payment_gateway=tx.payment_gateway,
        gateway_transaction_id=tx.gateway_transaction_id,
        created_at=tx.created_at,
    )

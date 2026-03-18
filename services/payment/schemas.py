"""Pydantic schemas for Payment Processor Service."""

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field

from shared.models.payment import SUPPORTED_CURRENCIES


# --- Currency detection schemas ---

class CurrencyDetectRequest(BaseModel):
    """Request to detect currency zone from country."""
    user_id: str = Field(..., min_length=1)
    country_code: str = Field(..., pattern=r"^[A-Z]{2}$", description="ISO 3166-1 alpha-2")


class CurrencyZoneResponse(BaseModel):
    """Currency zone detection result."""
    user_id: str
    country_code: str
    currency_code: str
    currency_name: str
    currency_symbol: str

    class Config:
        from_attributes = True


class CurrencyZoneSwitchRequest(BaseModel):
    """Request to switch currency zone (for travelers)."""
    user_id: str = Field(..., min_length=1)
    new_country_code: str = Field(..., pattern=r"^[A-Z]{2}$")


# --- Exchange rate schemas ---

class ExchangeRateResponse(BaseModel):
    """Exchange rate information."""
    from_currency: str
    to_currency: str
    rate: float
    fetched_at: datetime
    is_fresh: bool


class ExchangeRateListResponse(BaseModel):
    """List of exchange rates."""
    base_currency: str = "USD"
    rates: List[ExchangeRateResponse]


# --- Payment processing schemas ---

class CardInfo(BaseModel):
    """Card information - tokenized, never stored raw (PCI DSS)."""
    card_token: str = Field(..., min_length=1, description="Tokenized card reference")
    card_last_four: str = Field(..., pattern=r"^\d{4}$", description="Last 4 digits for display")
    card_brand: Optional[str] = None


class PaymentProcessRequest(BaseModel):
    """Request to process a payment."""
    booking_id: str = Field(..., min_length=1)
    customer_id: str = Field(..., min_length=1)
    driver_id: Optional[str] = None
    local_currency: str = Field(..., pattern=r"^[A-Z]{3}$")
    local_amount: float = Field(..., gt=0.0)
    payment_method: str = Field(default="card", pattern=r"^(card|wallet)$")
    payment_gateway: str = Field(default="stripe", pattern=r"^(stripe|adyen)$")
    card_info: Optional[CardInfo] = None
    idempotency_key: Optional[str] = Field(None, description="Unique key to prevent duplicate payments")


class PaymentProcessResponse(BaseModel):
    """Payment processing result."""
    transaction_id: str
    booking_id: str
    status: str
    local_currency: str
    local_amount: float
    base_currency: str
    base_amount: float
    exchange_rate: float
    payment_gateway: str
    gateway_transaction_id: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --- Payment history schemas ---

class PaymentHistoryFilter(BaseModel):
    """Filters for payment history."""
    customer_id: str = Field(..., min_length=1)
    status: Optional[str] = None
    currency: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class TransactionResponse(BaseModel):
    """Transaction record response."""
    id: str
    booking_id: str
    customer_id: str
    driver_id: Optional[str] = None
    local_currency: str
    local_amount: float
    base_currency: str
    base_amount: float
    exchange_rate: float
    payment_method: str
    payment_gateway: str
    status: str
    failure_reason: Optional[str] = None
    created_at: datetime
    processed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PaymentHistoryResponse(BaseModel):
    """Payment history response."""
    transactions: List[TransactionResponse]
    total: int
    limit: int
    offset: int


class TransactionExportResponse(BaseModel):
    """Transaction export result."""
    format: str
    data: str
    record_count: int

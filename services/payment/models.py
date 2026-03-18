"""SQLAlchemy database models for Payment Processor Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.base import Base


class TransactionDB(Base):
    """Transaction record with dual currency storage."""

    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    booking_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    driver_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)

    # Local currency (customer's currency)
    local_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    local_amount: Mapped[float] = mapped_column(Float, nullable=False)

    # Base currency (USD)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    base_amount: Mapped[float] = mapped_column(Float, nullable=False)

    # Exchange rate used
    exchange_rate: Mapped[float] = mapped_column(Float, nullable=False)
    exchange_rate_timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Payment details
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False)
    payment_gateway: Mapped[str] = mapped_column(String(30), nullable=False)
    gateway_transaction_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    card_token: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    card_last_four: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)

    # Status
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    refunded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class ExchangeRateDB(Base):
    """Cached exchange rates."""

    __tablename__ = "exchange_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    to_currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    rate: Mapped[float] = mapped_column(Float, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class CurrencyZoneDB(Base):
    """User currency zone preferences."""

    __tablename__ = "currency_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    is_traveler_override: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

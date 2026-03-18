"""Payment, transaction, and currency models."""

from datetime import datetime
from typing import Optional
from pydantic import Field, field_validator, model_validator
from .base import BaseModel, TimestampMixin


# Supported currencies as per Requirement 3.2
SUPPORTED_CURRENCIES = {
    "USD", "EUR", "GBP", "JPY", "CNY", "INR", "AUD", "CAD", "BRL", "MXN"
}


class CurrencyZone(BaseModel):
    """Currency zone configuration for a geographical region."""

    country_code: str = Field(
        ...,
        description="ISO 3166-1 alpha-2 country code",
        pattern=r"^[A-Z]{2}$",
    )
    currency_code: str = Field(
        ...,
        description="ISO 4217 currency code",
        pattern=r"^[A-Z]{3}$",
    )
    currency_name: str = Field(..., description="Full currency name")
    currency_symbol: str = Field(..., description="Currency symbol (e.g., $, €, ¥)")

    @field_validator("currency_code")
    @classmethod
    def validate_currency_code(cls, v: str) -> str:
        """Ensure currency is supported."""
        if v not in SUPPORTED_CURRENCIES:
            raise ValueError(
                f"Currency {v} is not supported. Supported currencies: {', '.join(sorted(SUPPORTED_CURRENCIES))}"
            )
        return v


class ExchangeRate(TimestampMixin):
    """Exchange rate between two currencies with timestamp tracking."""

    from_currency: str = Field(
        ...,
        description="Source currency code (ISO 4217)",
        pattern=r"^[A-Z]{3}$",
    )
    to_currency: str = Field(
        ...,
        description="Target currency code (ISO 4217)",
        pattern=r"^[A-Z]{3}$",
    )
    rate: float = Field(
        ...,
        description="Exchange rate (1 from_currency = rate * to_currency)",
        gt=0.0,
    )
    fetched_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp when rate was fetched",
    )

    @field_validator("from_currency", "to_currency")
    @classmethod
    def validate_currency_codes(cls, v: str) -> str:
        """Ensure currencies are supported."""
        if v not in SUPPORTED_CURRENCIES:
            raise ValueError(
                f"Currency {v} is not supported. Supported currencies: {', '.join(sorted(SUPPORTED_CURRENCIES))}"
            )
        return v

    @model_validator(mode="after")
    def validate_different_currencies(self) -> "ExchangeRate":
        """Ensure from and to currencies are different."""
        if self.from_currency == self.to_currency:
            raise ValueError("From and to currencies must be different")
        return self

    def is_fresh(self, max_age_minutes: int = 60) -> bool:
        """Check if exchange rate is fresh (within max_age_minutes)."""
        age = datetime.utcnow() - self.fetched_at
        return age.total_seconds() / 60 <= max_age_minutes

    def convert(self, amount: float) -> float:
        """Convert amount from source to target currency."""
        return amount * self.rate

    def reverse_rate(self) -> float:
        """Get the reverse exchange rate."""
        return 1.0 / self.rate


class Transaction(TimestampMixin):
    """Transaction record with dual currency storage."""

    id: Optional[str] = Field(None, description="Unique transaction identifier")
    booking_id: str = Field(..., description="Associated booking ID")
    customer_id: str = Field(..., description="Customer who made the payment")
    driver_id: Optional[str] = Field(None, description="Driver who received payment")
    
    # Local currency (customer's currency)
    local_currency: str = Field(
        ...,
        description="Local currency code (ISO 4217)",
        pattern=r"^[A-Z]{3}$",
    )
    local_amount: float = Field(
        ...,
        description="Amount in local currency",
        ge=0.0,
    )
    
    # Base currency (platform's base currency, typically USD)
    base_currency: str = Field(
        default="USD",
        description="Base currency code (ISO 4217)",
        pattern=r"^[A-Z]{3}$",
    )
    base_amount: float = Field(
        ...,
        description="Amount in base currency",
        ge=0.0,
    )
    
    # Exchange rate used
    exchange_rate: float = Field(
        ...,
        description="Exchange rate used (local to base)",
        gt=0.0,
    )
    exchange_rate_timestamp: datetime = Field(
        ...,
        description="Timestamp of exchange rate used",
    )
    
    # Payment details
    payment_method: str = Field(..., description="Payment method (e.g., 'card', 'wallet')")
    payment_gateway: str = Field(..., description="Payment gateway used")
    payment_gateway_transaction_id: Optional[str] = Field(
        None,
        description="Transaction ID from payment gateway",
    )
    
    # Transaction status
    status: str = Field(
        default="pending",
        description="Transaction status (pending, completed, failed, refunded)",
    )
    
    # Audit fields
    processed_at: Optional[datetime] = Field(
        None,
        description="Timestamp when transaction was processed",
    )
    refunded_at: Optional[datetime] = Field(
        None,
        description="Timestamp when transaction was refunded",
    )
    failure_reason: Optional[str] = Field(
        None,
        description="Reason for transaction failure",
    )

    @field_validator("local_currency", "base_currency")
    @classmethod
    def validate_currency_codes(cls, v: str) -> str:
        """Ensure currencies are supported."""
        if v not in SUPPORTED_CURRENCIES:
            raise ValueError(
                f"Currency {v} is not supported. Supported currencies: {', '.join(sorted(SUPPORTED_CURRENCIES))}"
            )
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Ensure status is valid."""
        valid_statuses = {"pending", "completed", "failed", "refunded"}
        if v not in valid_statuses:
            raise ValueError(f"Status must be one of: {', '.join(valid_statuses)}")
        return v

    def mark_completed(self) -> None:
        """Mark transaction as completed."""
        if self.status != "pending":
            raise ValueError(f"Cannot complete transaction with status: {self.status}")
        self.status = "completed"
        self.processed_at = datetime.utcnow()
        self.update_timestamp()

    def mark_failed(self, reason: str) -> None:
        """Mark transaction as failed with reason."""
        if self.status != "pending":
            raise ValueError(f"Cannot fail transaction with status: {self.status}")
        self.status = "failed"
        self.failure_reason = reason
        self.processed_at = datetime.utcnow()
        self.update_timestamp()

    def mark_refunded(self) -> None:
        """Mark transaction as refunded."""
        if self.status != "completed":
            raise ValueError("Can only refund completed transactions")
        self.status = "refunded"
        self.refunded_at = datetime.utcnow()
        self.update_timestamp()

    def verify_dual_currency_consistency(self) -> bool:
        """Verify that local and base amounts are consistent with exchange rate."""
        expected_base_amount = self.local_amount * self.exchange_rate
        # Allow small floating point differences (0.01 in base currency)
        return abs(self.base_amount - expected_base_amount) < 0.01


class Payment(TimestampMixin):
    """Payment model for booking payments."""

    id: Optional[str] = Field(None, description="Unique payment identifier")
    booking_id: str = Field(..., description="Associated booking ID")
    customer_id: str = Field(..., description="Customer making the payment")
    
    # Amount details
    currency: str = Field(
        ...,
        description="Payment currency code (ISO 4217)",
        pattern=r"^[A-Z]{3}$",
    )
    amount: float = Field(
        ...,
        description="Payment amount",
        ge=0.0,
    )
    
    # Payment breakdown
    base_fare: float = Field(default=0.0, description="Base fare component", ge=0.0)
    distance_fare: float = Field(default=0.0, description="Distance-based fare", ge=0.0)
    time_fare: float = Field(default=0.0, description="Time-based fare", ge=0.0)
    surge_multiplier: float = Field(default=1.0, description="Surge pricing multiplier", ge=1.0)
    
    # Payment method
    payment_method: str = Field(..., description="Payment method type")
    
    # Status
    status: str = Field(
        default="pending",
        description="Payment status (pending, authorized, captured, failed, refunded)",
    )
    
    # Related transaction
    transaction_id: Optional[str] = Field(
        None,
        description="Associated transaction ID",
    )
    
    # Timestamps
    authorized_at: Optional[datetime] = Field(
        None,
        description="Timestamp when payment was authorized",
    )
    captured_at: Optional[datetime] = Field(
        None,
        description="Timestamp when payment was captured",
    )
    failed_at: Optional[datetime] = Field(
        None,
        description="Timestamp when payment failed",
    )
    refunded_at: Optional[datetime] = Field(
        None,
        description="Timestamp when payment was refunded",
    )

    @field_validator("currency")
    @classmethod
    def validate_currency_code(cls, v: str) -> str:
        """Ensure currency is supported."""
        if v not in SUPPORTED_CURRENCIES:
            raise ValueError(
                f"Currency {v} is not supported. Supported currencies: {', '.join(sorted(SUPPORTED_CURRENCIES))}"
            )
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Ensure status is valid."""
        valid_statuses = {"pending", "authorized", "captured", "failed", "refunded"}
        if v not in valid_statuses:
            raise ValueError(f"Status must be one of: {', '.join(valid_statuses)}")
        return v

    def calculate_total(self) -> float:
        """Calculate total payment amount from components."""
        subtotal = self.base_fare + self.distance_fare + self.time_fare
        return subtotal * self.surge_multiplier

    def authorize(self) -> None:
        """Mark payment as authorized."""
        if self.status != "pending":
            raise ValueError(f"Cannot authorize payment with status: {self.status}")
        self.status = "authorized"
        self.authorized_at = datetime.utcnow()
        self.update_timestamp()

    def capture(self) -> None:
        """Mark payment as captured."""
        if self.status != "authorized":
            raise ValueError("Can only capture authorized payments")
        self.status = "captured"
        self.captured_at = datetime.utcnow()
        self.update_timestamp()

    def fail(self) -> None:
        """Mark payment as failed."""
        if self.status not in {"pending", "authorized"}:
            raise ValueError(f"Cannot fail payment with status: {self.status}")
        self.status = "failed"
        self.failed_at = datetime.utcnow()
        self.update_timestamp()

    def refund(self) -> None:
        """Mark payment as refunded."""
        if self.status != "captured":
            raise ValueError("Can only refund captured payments")
        self.status = "refunded"
        self.refunded_at = datetime.utcnow()
        self.update_timestamp()

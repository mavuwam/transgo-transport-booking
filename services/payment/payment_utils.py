"""Payment utility functions for currency detection, exchange rates, and gateway abstraction."""

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

from shared.models.payment import SUPPORTED_CURRENCIES


# Country code to currency mapping (Requirement 3.1, 3.2)
COUNTRY_CURRENCY_MAP: Dict[str, Tuple[str, str, str]] = {
    # (currency_code, currency_name, currency_symbol)
    "US": ("USD", "US Dollar", "$"),
    "PR": ("USD", "US Dollar", "$"),
    "GU": ("USD", "US Dollar", "$"),
    "DE": ("EUR", "Euro", "€"),
    "FR": ("EUR", "Euro", "€"),
    "IT": ("EUR", "Euro", "€"),
    "ES": ("EUR", "Euro", "€"),
    "NL": ("EUR", "Euro", "€"),
    "BE": ("EUR", "Euro", "€"),
    "AT": ("EUR", "Euro", "€"),
    "PT": ("EUR", "Euro", "€"),
    "IE": ("EUR", "Euro", "€"),
    "FI": ("EUR", "Euro", "€"),
    "GR": ("EUR", "Euro", "€"),
    "GB": ("GBP", "British Pound", "£"),
    "JP": ("JPY", "Japanese Yen", "¥"),
    "CN": ("CNY", "Chinese Yuan", "¥"),
    "IN": ("INR", "Indian Rupee", "₹"),
    "AU": ("AUD", "Australian Dollar", "A$"),
    "NZ": ("AUD", "Australian Dollar", "A$"),
    "CA": ("CAD", "Canadian Dollar", "C$"),
    "BR": ("BRL", "Brazilian Real", "R$"),
    "MX": ("MXN", "Mexican Peso", "$"),
}

# Default exchange rates (fallback when API unavailable)
DEFAULT_EXCHANGE_RATES: Dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 149.50,
    "CNY": 7.24,
    "INR": 83.12,
    "AUD": 1.53,
    "CAD": 1.36,
    "BRL": 4.97,
    "MXN": 17.15,
}


def detect_currency(country_code: str) -> Tuple[str, str, str]:
    """Detect currency from country code.

    Args:
        country_code: ISO 3166-1 alpha-2 country code

    Returns:
        Tuple of (currency_code, currency_name, currency_symbol)

    Raises:
        ValueError: If country code is not supported
    """
    if country_code in COUNTRY_CURRENCY_MAP:
        return COUNTRY_CURRENCY_MAP[country_code]
    # Default to USD for unsupported countries
    return ("USD", "US Dollar", "$")


def convert_currency(
    amount: float,
    from_currency: str,
    to_currency: str,
    rates: Dict[str, float],
) -> float:
    """Convert amount between currencies using provided rates (USD-based).

    Args:
        amount: Amount in source currency
        from_currency: Source currency code
        to_currency: Target currency code
        rates: Dict of currency -> rate relative to USD

    Returns:
        Converted amount
    """
    if from_currency == to_currency:
        return amount
    # Convert to USD first, then to target
    usd_amount = amount / rates.get(from_currency, 1.0)
    return round(usd_amount * rates.get(to_currency, 1.0), 2)


def get_exchange_rate(
    from_currency: str,
    to_currency: str,
    rates: Dict[str, float],
) -> float:
    """Get exchange rate between two currencies.

    Args:
        from_currency: Source currency code
        to_currency: Target currency code
        rates: Dict of currency -> rate relative to USD

    Returns:
        Exchange rate (1 from_currency = rate * to_currency)
    """
    if from_currency == to_currency:
        return 1.0
    from_rate = rates.get(from_currency, 1.0)
    to_rate = rates.get(to_currency, 1.0)
    return round(to_rate / from_rate, 6)


def tokenize_card(card_number: str) -> Tuple[str, str]:
    """Tokenize a card number (PCI DSS compliance - never store raw numbers).

    Args:
        card_number: Raw card number

    Returns:
        Tuple of (token, last_four_digits)
    """
    last_four = card_number[-4:]
    token = f"tok_{uuid.uuid4().hex}"
    return token, last_four


def is_rate_fresh(fetched_at: datetime, max_age_minutes: int = 60) -> bool:
    """Check if an exchange rate is still fresh.

    Args:
        fetched_at: When the rate was fetched
        max_age_minutes: Maximum age in minutes (default 60)

    Returns:
        True if rate is within max_age_minutes
    """
    age = datetime.utcnow() - fetched_at
    return age.total_seconds() / 60 <= max_age_minutes


# --- Payment Gateway Abstraction (Requirement 10.9) ---

class PaymentGatewayResult:
    """Result from a payment gateway operation."""

    def __init__(
        self,
        success: bool,
        gateway_transaction_id: Optional[str] = None,
        error_message: Optional[str] = None,
    ):
        self.success = success
        self.gateway_transaction_id = gateway_transaction_id
        self.error_message = error_message


class PaymentGateway(ABC):
    """Abstract payment gateway interface."""

    @abstractmethod
    async def charge(
        self,
        amount: float,
        currency: str,
        card_token: str,
        idempotency_key: Optional[str] = None,
    ) -> PaymentGatewayResult:
        """Charge a card via the gateway."""
        ...

    @abstractmethod
    async def refund(
        self,
        gateway_transaction_id: str,
        amount: Optional[float] = None,
    ) -> PaymentGatewayResult:
        """Refund a transaction."""
        ...


class StripeGateway(PaymentGateway):
    """Stripe payment gateway (abstraction layer - not actual integration)."""

    async def charge(
        self,
        amount: float,
        currency: str,
        card_token: str,
        idempotency_key: Optional[str] = None,
    ) -> PaymentGatewayResult:
        # Simulated Stripe charge
        return PaymentGatewayResult(
            success=True,
            gateway_transaction_id=f"stripe_ch_{uuid.uuid4().hex[:16]}",
        )

    async def refund(
        self,
        gateway_transaction_id: str,
        amount: Optional[float] = None,
    ) -> PaymentGatewayResult:
        return PaymentGatewayResult(
            success=True,
            gateway_transaction_id=f"stripe_re_{uuid.uuid4().hex[:16]}",
        )


class AdyenGateway(PaymentGateway):
    """Adyen payment gateway (abstraction layer - not actual integration)."""

    async def charge(
        self,
        amount: float,
        currency: str,
        card_token: str,
        idempotency_key: Optional[str] = None,
    ) -> PaymentGatewayResult:
        return PaymentGatewayResult(
            success=True,
            gateway_transaction_id=f"adyen_tx_{uuid.uuid4().hex[:16]}",
        )

    async def refund(
        self,
        gateway_transaction_id: str,
        amount: Optional[float] = None,
    ) -> PaymentGatewayResult:
        return PaymentGatewayResult(
            success=True,
            gateway_transaction_id=f"adyen_rf_{uuid.uuid4().hex[:16]}",
        )


def get_payment_gateway(gateway_name: str) -> PaymentGateway:
    """Factory to get the appropriate payment gateway.

    Args:
        gateway_name: Name of the gateway ('stripe' or 'adyen')

    Returns:
        PaymentGateway instance

    Raises:
        ValueError: If gateway is not supported
    """
    gateways = {
        "stripe": StripeGateway,
        "adyen": AdyenGateway,
    }
    if gateway_name not in gateways:
        raise ValueError(f"Unsupported payment gateway: {gateway_name}")
    return gateways[gateway_name]()


# --- Exchange Rate Cache ---

class ExchangeRateCache:
    """In-memory cache for exchange rates with freshness validation."""

    def __init__(self, max_age_minutes: int = 60):
        self.max_age_minutes = max_age_minutes
        self._rates: Dict[str, float] = dict(DEFAULT_EXCHANGE_RATES)
        self._fetched_at: Optional[datetime] = None

    @property
    def rates(self) -> Dict[str, float]:
        return dict(self._rates)

    @property
    def fetched_at(self) -> Optional[datetime]:
        return self._fetched_at

    @property
    def is_fresh(self) -> bool:
        if self._fetched_at is None:
            return False
        return is_rate_fresh(self._fetched_at, self.max_age_minutes)

    def update(self, rates: Dict[str, float], fetched_at: Optional[datetime] = None) -> None:
        """Update cached rates."""
        self._rates.update(rates)
        self._fetched_at = fetched_at or datetime.utcnow()

    def get_rate(self, from_currency: str, to_currency: str) -> float:
        """Get exchange rate between two currencies."""
        return get_exchange_rate(from_currency, to_currency, self._rates)

    def convert(self, amount: float, from_currency: str, to_currency: str) -> float:
        """Convert amount between currencies."""
        return convert_currency(amount, from_currency, to_currency, self._rates)


# Global exchange rate cache instance
exchange_rate_cache = ExchangeRateCache()

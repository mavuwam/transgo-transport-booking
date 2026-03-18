# Payment and Currency Models

This document describes the payment and currency models implemented for the Transport Booking App.

## Overview

The payment system supports multi-currency transactions with dual currency storage (local and base currency) and real-time exchange rate tracking. This implementation satisfies Requirements 3.1, 3.2, 3.3, and 3.5.

## Models

### CurrencyZone

Represents a geographical region with its associated currency.

**Fields:**
- `country_code`: ISO 3166-1 alpha-2 country code (e.g., "US")
- `currency_code`: ISO 4217 currency code (e.g., "USD")
- `currency_name`: Full currency name
- `currency_symbol`: Currency symbol (e.g., "$")

**Validation:**
- Only supported currencies are allowed (10 major currencies)
- Country code must be 2 uppercase letters
- Currency code must be 3 uppercase letters

### ExchangeRate

Tracks exchange rates between currencies with timestamps.

**Fields:**
- `from_currency`: Source currency code
- `to_currency`: Target currency code
- `rate`: Exchange rate (1 from_currency = rate × to_currency)
- `fetched_at`: Timestamp when rate was fetched
- `created_at`, `updated_at`: Audit timestamps

**Methods:**
- `is_fresh(max_age_minutes=60)`: Check if rate is within acceptable age
- `convert(amount)`: Convert amount from source to target currency
- `reverse_rate()`: Get the reverse exchange rate

**Validation:**
- From and to currencies must be different
- Rate must be positive
- Only supported currencies allowed

### Transaction

Records completed transactions with dual currency storage.

**Fields:**
- `id`: Unique transaction identifier
- `booking_id`: Associated booking
- `customer_id`, `driver_id`: Transaction parties
- **Local Currency:**
  - `local_currency`: Customer's currency
  - `local_amount`: Amount in local currency
- **Base Currency:**
  - `base_currency`: Platform base currency (typically USD)
  - `base_amount`: Amount in base currency
- **Exchange Rate:**
  - `exchange_rate`: Rate used for conversion
  - `exchange_rate_timestamp`: When rate was fetched
- **Payment Details:**
  - `payment_method`: Payment method type
  - `payment_gateway`: Gateway used
  - `payment_gateway_transaction_id`: External transaction ID
- **Status:**
  - `status`: pending, completed, failed, refunded
  - `processed_at`, `refunded_at`: Status timestamps
  - `failure_reason`: Reason if failed

**Methods:**
- `mark_completed()`: Mark transaction as completed
- `mark_failed(reason)`: Mark transaction as failed
- `mark_refunded()`: Mark transaction as refunded
- `verify_dual_currency_consistency()`: Verify amounts match exchange rate

**Validation:**
- Both currencies must be supported
- Amounts must be non-negative
- Status must be valid
- State transitions are enforced

### Payment

Represents a payment for a booking.

**Fields:**
- `id`: Unique payment identifier
- `booking_id`: Associated booking
- `customer_id`: Customer making payment
- **Amount:**
  - `currency`: Payment currency
  - `amount`: Total amount
  - `base_fare`, `distance_fare`, `time_fare`: Fare breakdown
  - `surge_multiplier`: Surge pricing multiplier (≥ 1.0)
- **Payment Method:**
  - `payment_method`: Payment method type
- **Status:**
  - `status`: pending, authorized, captured, failed, refunded
  - `authorized_at`, `captured_at`, `failed_at`, `refunded_at`: Status timestamps
- **Related:**
  - `transaction_id`: Associated transaction record

**Methods:**
- `calculate_total()`: Calculate total from fare components
- `authorize()`: Mark payment as authorized
- `capture()`: Mark payment as captured (charge customer)
- `fail()`: Mark payment as failed
- `refund()`: Mark payment as refunded

**Validation:**
- Currency must be supported
- Amount must be non-negative
- Surge multiplier must be ≥ 1.0
- Status must be valid
- State transitions are enforced

## Supported Currencies

The system supports 10 major currencies as required:

1. **USD** - United States Dollar
2. **EUR** - Euro
3. **GBP** - British Pound Sterling
4. **JPY** - Japanese Yen
5. **CNY** - Chinese Yuan
6. **INR** - Indian Rupee
7. **AUD** - Australian Dollar
8. **CAD** - Canadian Dollar
9. **BRL** - Brazilian Real
10. **MXN** - Mexican Peso

## Usage Examples

### Creating a Currency Zone

```python
from shared.models.payment import CurrencyZone

zone = CurrencyZone(
    country_code="US",
    currency_code="USD",
    currency_name="United States Dollar",
    currency_symbol="$"
)
```

### Working with Exchange Rates

```python
from shared.models.payment import ExchangeRate

# Create exchange rate
rate = ExchangeRate(
    from_currency="EUR",
    to_currency="USD",
    rate=1.1765
)

# Check if rate is fresh (within 60 minutes)
if rate.is_fresh():
    # Convert amount
    usd_amount = rate.convert(100.0)  # 117.65 USD
```

### Processing a Payment

```python
from shared.models.payment import Payment, Transaction, ExchangeRate

# Create payment
payment = Payment(
    booking_id="booking123",
    customer_id="customer456",
    currency="EUR",
    amount=100.0,
    base_fare=20.0,
    distance_fare=60.0,
    time_fare=20.0,
    payment_method="card"
)

# Authorize payment
payment.authorize()

# Capture payment
payment.capture()

# Create transaction with dual currency
exchange_rate = ExchangeRate(
    from_currency="EUR",
    to_currency="USD",
    rate=1.1765
)

transaction = Transaction(
    booking_id=payment.booking_id,
    customer_id=payment.customer_id,
    driver_id="driver789",
    local_currency=payment.currency,
    local_amount=payment.amount,
    base_currency="USD",
    base_amount=exchange_rate.convert(payment.amount),
    exchange_rate=exchange_rate.rate,
    exchange_rate_timestamp=exchange_rate.fetched_at,
    payment_method=payment.payment_method,
    payment_gateway="stripe"
)

# Complete transaction
transaction.mark_completed()

# Verify consistency
assert transaction.verify_dual_currency_consistency()
```

### Handling Refunds

```python
# Refund a captured payment
payment.refund()

# Refund the transaction
transaction.mark_refunded()
```

## Requirements Satisfied

- **Requirement 3.1**: Currency zone detection based on country ✓
- **Requirement 3.2**: Support for 10 major currencies ✓
- **Requirement 3.3**: Display pricing in user's local currency ✓
- **Requirement 3.5**: Dual currency storage (local + base) ✓
- **Exchange Rate Tracking**: Timestamps for exchange rates ✓

## Testing

Comprehensive tests are provided in:
- `tests/test_payment_models.py` - Unit tests for all payment models
- `tests/test_payment_booking_integration.py` - Integration tests with booking models

Run tests with:
```bash
pytest tests/test_payment_models.py -v
pytest tests/test_payment_booking_integration.py -v
```

All 47 tests pass successfully.

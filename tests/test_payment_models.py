"""Tests for payment and currency models."""

import pytest
from datetime import datetime, timedelta
from pydantic import ValidationError

from shared.models.payment import (
    CurrencyZone,
    ExchangeRate,
    Transaction,
    Payment,
    SUPPORTED_CURRENCIES,
)


class TestCurrencyZone:
    """Test currency zone model."""

    def test_currency_zone_creation(self):
        """Test currency zone model creation."""
        zone = CurrencyZone(
            country_code="US",
            currency_code="USD",
            currency_name="United States Dollar",
            currency_symbol="$",
        )
        assert zone.country_code == "US"
        assert zone.currency_code == "USD"
        assert zone.currency_name == "United States Dollar"
        assert zone.currency_symbol == "$"

    def test_currency_zone_supported_currencies(self):
        """Test that all 10 required currencies are supported."""
        required_currencies = {"USD", "EUR", "GBP", "JPY", "CNY", "INR", "AUD", "CAD", "BRL", "MXN"}
        assert required_currencies.issubset(SUPPORTED_CURRENCIES)
        assert len(SUPPORTED_CURRENCIES) >= 10

    def test_currency_zone_unsupported_currency(self):
        """Test currency zone rejects unsupported currencies."""
        with pytest.raises(ValidationError, match="not supported"):
            CurrencyZone(
                country_code="XX",
                currency_code="XXX",
                currency_name="Invalid Currency",
                currency_symbol="X",
            )

    def test_currency_zone_invalid_country_code(self):
        """Test currency zone validates country code format."""
        with pytest.raises(ValidationError):
            CurrencyZone(
                country_code="USA",  # Should be 2 letters
                currency_code="USD",
                currency_name="United States Dollar",
                currency_symbol="$",
            )

    def test_currency_zone_invalid_currency_code(self):
        """Test currency zone validates currency code format."""
        with pytest.raises(ValidationError):
            CurrencyZone(
                country_code="US",
                currency_code="US",  # Should be 3 letters
                currency_name="United States Dollar",
                currency_symbol="$",
            )


class TestExchangeRate:
    """Test exchange rate model."""

    def test_exchange_rate_creation(self):
        """Test exchange rate model creation."""
        rate = ExchangeRate(
            from_currency="USD",
            to_currency="EUR",
            rate=0.85,
        )
        assert rate.from_currency == "USD"
        assert rate.to_currency == "EUR"
        assert rate.rate == 0.85
        assert isinstance(rate.fetched_at, datetime)

    def test_exchange_rate_unsupported_currency(self):
        """Test exchange rate rejects unsupported currencies."""
        with pytest.raises(ValidationError, match="not supported"):
            ExchangeRate(
                from_currency="USD",
                to_currency="XXX",
                rate=1.0,
            )

    def test_exchange_rate_same_currency(self):
        """Test exchange rate rejects same from and to currencies."""
        with pytest.raises(ValidationError, match="must be different"):
            ExchangeRate(
                from_currency="USD",
                to_currency="USD",
                rate=1.0,
            )

    def test_exchange_rate_negative_rate(self):
        """Test exchange rate rejects negative rates."""
        with pytest.raises(ValidationError):
            ExchangeRate(
                from_currency="USD",
                to_currency="EUR",
                rate=-0.85,
            )

    def test_exchange_rate_zero_rate(self):
        """Test exchange rate rejects zero rates."""
        with pytest.raises(ValidationError):
            ExchangeRate(
                from_currency="USD",
                to_currency="EUR",
                rate=0.0,
            )

    def test_exchange_rate_is_fresh(self):
        """Test exchange rate freshness check."""
        # Fresh rate (just created)
        rate = ExchangeRate(
            from_currency="USD",
            to_currency="EUR",
            rate=0.85,
        )
        assert rate.is_fresh(max_age_minutes=60)

        # Old rate (61 minutes ago)
        old_rate = ExchangeRate(
            from_currency="USD",
            to_currency="EUR",
            rate=0.85,
            fetched_at=datetime.utcnow() - timedelta(minutes=61),
        )
        assert not old_rate.is_fresh(max_age_minutes=60)

        # Rate within custom threshold
        rate_30min = ExchangeRate(
            from_currency="USD",
            to_currency="EUR",
            rate=0.85,
            fetched_at=datetime.utcnow() - timedelta(minutes=30),
        )
        assert rate_30min.is_fresh(max_age_minutes=60)
        assert not rate_30min.is_fresh(max_age_minutes=20)

    def test_exchange_rate_convert(self):
        """Test currency conversion."""
        rate = ExchangeRate(
            from_currency="USD",
            to_currency="EUR",
            rate=0.85,
        )
        assert rate.convert(100.0) == 85.0
        assert rate.convert(50.0) == 42.5

    def test_exchange_rate_reverse_rate(self):
        """Test reverse exchange rate calculation."""
        rate = ExchangeRate(
            from_currency="USD",
            to_currency="EUR",
            rate=0.85,
        )
        reverse = rate.reverse_rate()
        assert abs(reverse - 1.176470588) < 0.0001  # 1/0.85


class TestTransaction:
    """Test transaction model."""

    def test_transaction_creation(self):
        """Test transaction model creation with dual currency storage."""
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            driver_id="driver789",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        assert transaction.booking_id == "booking123"
        assert transaction.local_currency == "EUR"
        assert transaction.local_amount == 100.0
        assert transaction.base_currency == "USD"
        assert transaction.base_amount == 117.65
        assert transaction.status == "pending"

    def test_transaction_unsupported_currency(self):
        """Test transaction rejects unsupported currencies."""
        with pytest.raises(ValidationError, match="not supported"):
            Transaction(
                booking_id="booking123",
                customer_id="customer456",
                local_currency="XXX",
                local_amount=100.0,
                base_currency="USD",
                base_amount=100.0,
                exchange_rate=1.0,
                exchange_rate_timestamp=datetime.utcnow(),
                payment_method="card",
                payment_gateway="stripe",
            )

    def test_transaction_negative_amount(self):
        """Test transaction rejects negative amounts."""
        with pytest.raises(ValidationError):
            Transaction(
                booking_id="booking123",
                customer_id="customer456",
                local_currency="EUR",
                local_amount=-100.0,
                base_currency="USD",
                base_amount=117.65,
                exchange_rate=1.1765,
                exchange_rate_timestamp=datetime.utcnow(),
                payment_method="card",
                payment_gateway="stripe",
            )

    def test_transaction_invalid_status(self):
        """Test transaction rejects invalid status."""
        with pytest.raises(ValidationError, match="Status must be one of"):
            Transaction(
                booking_id="booking123",
                customer_id="customer456",
                local_currency="EUR",
                local_amount=100.0,
                base_currency="USD",
                base_amount=117.65,
                exchange_rate=1.1765,
                exchange_rate_timestamp=datetime.utcnow(),
                payment_method="card",
                payment_gateway="stripe",
                status="invalid_status",
            )

    def test_transaction_mark_completed(self):
        """Test marking transaction as completed."""
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        
        transaction.mark_completed()
        assert transaction.status == "completed"
        assert transaction.processed_at is not None

    def test_transaction_mark_completed_invalid_state(self):
        """Test cannot complete non-pending transaction."""
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
            status="completed",
        )
        
        with pytest.raises(ValueError, match="Cannot complete transaction"):
            transaction.mark_completed()

    def test_transaction_mark_failed(self):
        """Test marking transaction as failed."""
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        
        transaction.mark_failed("Insufficient funds")
        assert transaction.status == "failed"
        assert transaction.failure_reason == "Insufficient funds"
        assert transaction.processed_at is not None

    def test_transaction_mark_refunded(self):
        """Test marking transaction as refunded."""
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
            status="completed",
        )
        
        transaction.mark_refunded()
        assert transaction.status == "refunded"
        assert transaction.refunded_at is not None

    def test_transaction_mark_refunded_invalid_state(self):
        """Test cannot refund non-completed transaction."""
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        
        with pytest.raises(ValueError, match="Can only refund completed"):
            transaction.mark_refunded()

    def test_transaction_dual_currency_consistency(self):
        """Test dual currency consistency verification."""
        # Consistent transaction
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        assert transaction.verify_dual_currency_consistency()

        # Inconsistent transaction (off by more than 0.01)
        inconsistent_transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=120.0,  # Should be ~117.65
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        assert not inconsistent_transaction.verify_dual_currency_consistency()

    def test_transaction_timestamps(self):
        """Test transaction has required timestamp fields."""
        transaction = Transaction(
            booking_id="booking123",
            customer_id="customer456",
            local_currency="EUR",
            local_amount=100.0,
            base_currency="USD",
            base_amount=117.65,
            exchange_rate=1.1765,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        
        assert isinstance(transaction.created_at, datetime)
        assert isinstance(transaction.updated_at, datetime)
        assert isinstance(transaction.exchange_rate_timestamp, datetime)


class TestPayment:
    """Test payment model."""

    def test_payment_creation(self):
        """Test payment model creation."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            base_fare=10.0,
            distance_fare=30.0,
            time_fare=10.0,
            payment_method="card",
        )
        assert payment.booking_id == "booking123"
        assert payment.currency == "USD"
        assert payment.amount == 50.0
        assert payment.status == "pending"

    def test_payment_unsupported_currency(self):
        """Test payment rejects unsupported currencies."""
        with pytest.raises(ValidationError, match="not supported"):
            Payment(
                booking_id="booking123",
                customer_id="customer456",
                currency="XXX",
                amount=50.0,
                payment_method="card",
            )

    def test_payment_negative_amount(self):
        """Test payment rejects negative amounts."""
        with pytest.raises(ValidationError):
            Payment(
                booking_id="booking123",
                customer_id="customer456",
                currency="USD",
                amount=-50.0,
                payment_method="card",
            )

    def test_payment_invalid_status(self):
        """Test payment rejects invalid status."""
        with pytest.raises(ValidationError, match="Status must be one of"):
            Payment(
                booking_id="booking123",
                customer_id="customer456",
                currency="USD",
                amount=50.0,
                payment_method="card",
                status="invalid_status",
            )

    def test_payment_calculate_total(self):
        """Test payment total calculation."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            base_fare=10.0,
            distance_fare=30.0,
            time_fare=10.0,
            surge_multiplier=1.5,
            payment_method="card",
        )
        
        total = payment.calculate_total()
        assert total == 75.0  # (10 + 30 + 10) * 1.5

    def test_payment_authorize(self):
        """Test payment authorization."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
        )
        
        payment.authorize()
        assert payment.status == "authorized"
        assert payment.authorized_at is not None

    def test_payment_authorize_invalid_state(self):
        """Test cannot authorize non-pending payment."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
            status="captured",
        )
        
        with pytest.raises(ValueError, match="Cannot authorize payment"):
            payment.authorize()

    def test_payment_capture(self):
        """Test payment capture."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
            status="authorized",
        )
        
        payment.capture()
        assert payment.status == "captured"
        assert payment.captured_at is not None

    def test_payment_capture_invalid_state(self):
        """Test cannot capture non-authorized payment."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
        )
        
        with pytest.raises(ValueError, match="Can only capture authorized"):
            payment.capture()

    def test_payment_fail(self):
        """Test payment failure."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
        )
        
        payment.fail()
        assert payment.status == "failed"
        assert payment.failed_at is not None

    def test_payment_fail_from_authorized(self):
        """Test payment can fail from authorized state."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
            status="authorized",
        )
        
        payment.fail()
        assert payment.status == "failed"

    def test_payment_fail_invalid_state(self):
        """Test cannot fail captured payment."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
            status="captured",
        )
        
        with pytest.raises(ValueError, match="Cannot fail payment"):
            payment.fail()

    def test_payment_refund(self):
        """Test payment refund."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
            status="captured",
        )
        
        payment.refund()
        assert payment.status == "refunded"
        assert payment.refunded_at is not None

    def test_payment_refund_invalid_state(self):
        """Test cannot refund non-captured payment."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
        )
        
        with pytest.raises(ValueError, match="Can only refund captured"):
            payment.refund()

    def test_payment_surge_multiplier_validation(self):
        """Test payment surge multiplier must be >= 1.0."""
        with pytest.raises(ValidationError):
            Payment(
                booking_id="booking123",
                customer_id="customer456",
                currency="USD",
                amount=50.0,
                surge_multiplier=0.5,  # Invalid, must be >= 1.0
                payment_method="card",
            )

    def test_payment_timestamps(self):
        """Test payment has required timestamp fields."""
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="USD",
            amount=50.0,
            payment_method="card",
        )
        
        assert isinstance(payment.created_at, datetime)
        assert isinstance(payment.updated_at, datetime)


class TestPaymentIntegration:
    """Test payment and transaction integration."""

    def test_payment_to_transaction_flow(self):
        """Test typical payment to transaction flow."""
        # Create payment
        payment = Payment(
            booking_id="booking123",
            customer_id="customer456",
            currency="EUR",
            amount=100.0,
            base_fare=20.0,
            distance_fare=60.0,
            time_fare=20.0,
            payment_method="card",
        )
        
        # Authorize payment
        payment.authorize()
        assert payment.status == "authorized"
        
        # Capture payment
        payment.capture()
        assert payment.status == "captured"
        
        # Create transaction record with dual currency
        exchange_rate = ExchangeRate(
            from_currency="EUR",
            to_currency="USD",
            rate=1.1765,
        )
        
        transaction = Transaction(
            booking_id=payment.booking_id,
            customer_id=payment.customer_id,
            local_currency=payment.currency,
            local_amount=payment.amount,
            base_currency="USD",
            base_amount=exchange_rate.convert(payment.amount),
            exchange_rate=exchange_rate.rate,
            exchange_rate_timestamp=exchange_rate.fetched_at,
            payment_method=payment.payment_method,
            payment_gateway="stripe",
        )
        
        # Complete transaction
        transaction.mark_completed()
        assert transaction.status == "completed"
        assert transaction.verify_dual_currency_consistency()

    def test_multi_currency_support(self):
        """Test all 10 required currencies are supported."""
        required_currencies = ["USD", "EUR", "GBP", "JPY", "CNY", "INR", "AUD", "CAD", "BRL", "MXN"]
        
        for currency in required_currencies:
            # Should not raise validation error
            payment = Payment(
                booking_id="booking123",
                customer_id="customer456",
                currency=currency,
                amount=100.0,
                payment_method="card",
            )
            assert payment.currency == currency
            
            transaction = Transaction(
                booking_id="booking123",
                customer_id="customer456",
                local_currency=currency,
                local_amount=100.0,
                base_currency="USD",
                base_amount=100.0,
                exchange_rate=1.0,
                exchange_rate_timestamp=datetime.utcnow(),
                payment_method="card",
                payment_gateway="stripe",
            )
            assert transaction.local_currency == currency

"""Tests for Payment Processor Service."""

import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.payment.main import app
from services.payment.models import Base, TransactionDB, ExchangeRateDB, CurrencyZoneDB
from services.payment.payment_utils import (
    convert_currency,
    detect_currency,
    exchange_rate_cache,
    get_exchange_rate,
    get_payment_gateway,
    is_rate_fresh,
    tokenize_card,
    DEFAULT_EXCHANGE_RATES,
    ExchangeRateCache,
    StripeGateway,
    AdyenGateway,
)
from shared.database.base import get_db


# Test database URL (in-memory SQLite)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

async_test_session_factory = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def override_get_db():
    """Override database dependency for testing."""
    async with async_test_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture
async def setup_database():
    """Create test database tables."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Initialize exchange rate cache for tests
    exchange_rate_cache.update(DEFAULT_EXCHANGE_RATES)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


# --- Utility function tests ---

class TestCurrencyDetection:
    """Tests for currency detection utility."""

    def test_detect_us_currency(self):
        code, name, symbol = detect_currency("US")
        assert code == "USD"
        assert name == "US Dollar"
        assert symbol == "$"

    def test_detect_eu_currency(self):
        code, name, symbol = detect_currency("DE")
        assert code == "EUR"
        assert name == "Euro"
        assert symbol == "€"

    def test_detect_gb_currency(self):
        code, name, symbol = detect_currency("GB")
        assert code == "GBP"
        assert name == "British Pound"
        assert symbol == "£"

    def test_detect_jp_currency(self):
        code, name, symbol = detect_currency("JP")
        assert code == "JPY"

    def test_detect_cn_currency(self):
        code, name, symbol = detect_currency("CN")
        assert code == "CNY"

    def test_detect_in_currency(self):
        code, name, symbol = detect_currency("IN")
        assert code == "INR"

    def test_detect_au_currency(self):
        code, name, symbol = detect_currency("AU")
        assert code == "AUD"

    def test_detect_ca_currency(self):
        code, name, symbol = detect_currency("CA")
        assert code == "CAD"

    def test_detect_br_currency(self):
        code, name, symbol = detect_currency("BR")
        assert code == "BRL"

    def test_detect_mx_currency(self):
        code, name, symbol = detect_currency("MX")
        assert code == "MXN"

    def test_detect_unknown_country_defaults_to_usd(self):
        code, name, symbol = detect_currency("ZZ")
        assert code == "USD"


class TestExchangeRateUtils:
    """Tests for exchange rate utility functions."""

    def test_same_currency_rate(self):
        rate = get_exchange_rate("USD", "USD", DEFAULT_EXCHANGE_RATES)
        assert rate == 1.0

    def test_usd_to_eur_rate(self):
        rate = get_exchange_rate("USD", "EUR", DEFAULT_EXCHANGE_RATES)
        assert rate == DEFAULT_EXCHANGE_RATES["EUR"]

    def test_convert_same_currency(self):
        result = convert_currency(100.0, "USD", "USD", DEFAULT_EXCHANGE_RATES)
        assert result == 100.0

    def test_convert_usd_to_eur(self):
        result = convert_currency(100.0, "USD", "EUR", DEFAULT_EXCHANGE_RATES)
        expected = round(100.0 * DEFAULT_EXCHANGE_RATES["EUR"], 2)
        assert result == expected

    def test_is_rate_fresh_true(self):
        assert is_rate_fresh(datetime.utcnow(), 60) is True

    def test_is_rate_fresh_false(self):
        old_time = datetime.utcnow() - timedelta(minutes=61)
        assert is_rate_fresh(old_time, 60) is False

    def test_is_rate_fresh_boundary(self):
        boundary_time = datetime.utcnow() - timedelta(minutes=59)
        assert is_rate_fresh(boundary_time, 60) is True


class TestExchangeRateCache:
    """Tests for ExchangeRateCache."""

    def test_cache_not_fresh_initially(self):
        cache = ExchangeRateCache()
        assert cache.is_fresh is False

    def test_cache_fresh_after_update(self):
        cache = ExchangeRateCache()
        cache.update(DEFAULT_EXCHANGE_RATES)
        assert cache.is_fresh is True

    def test_cache_get_rate(self):
        cache = ExchangeRateCache()
        cache.update(DEFAULT_EXCHANGE_RATES)
        rate = cache.get_rate("USD", "EUR")
        assert rate == DEFAULT_EXCHANGE_RATES["EUR"]

    def test_cache_convert(self):
        cache = ExchangeRateCache()
        cache.update(DEFAULT_EXCHANGE_RATES)
        result = cache.convert(100.0, "USD", "EUR")
        assert result == round(100.0 * DEFAULT_EXCHANGE_RATES["EUR"], 2)


class TestTokenization:
    """Tests for PCI DSS card tokenization."""

    def test_tokenize_card(self):
        token, last_four = tokenize_card("4111111111111234")
        assert token.startswith("tok_")
        assert last_four == "1234"

    def test_tokenize_card_unique_tokens(self):
        token1, _ = tokenize_card("4111111111111234")
        token2, _ = tokenize_card("4111111111111234")
        assert token1 != token2


class TestPaymentGateway:
    """Tests for payment gateway abstraction."""

    def test_get_stripe_gateway(self):
        gw = get_payment_gateway("stripe")
        assert isinstance(gw, StripeGateway)

    def test_get_adyen_gateway(self):
        gw = get_payment_gateway("adyen")
        assert isinstance(gw, AdyenGateway)

    def test_get_unsupported_gateway(self):
        with pytest.raises(ValueError, match="Unsupported"):
            get_payment_gateway("paypal")

    @pytest.mark.asyncio
    async def test_stripe_charge(self):
        gw = StripeGateway()
        result = await gw.charge(100.0, "USD", "tok_test")
        assert result.success is True
        assert result.gateway_transaction_id.startswith("stripe_ch_")

    @pytest.mark.asyncio
    async def test_adyen_charge(self):
        gw = AdyenGateway()
        result = await gw.charge(100.0, "EUR", "tok_test")
        assert result.success is True
        assert result.gateway_transaction_id.startswith("adyen_tx_")

    @pytest.mark.asyncio
    async def test_stripe_refund(self):
        gw = StripeGateway()
        result = await gw.refund("stripe_ch_abc123")
        assert result.success is True
        assert result.gateway_transaction_id.startswith("stripe_re_")


# --- API endpoint tests ---

class TestHealthCheck:
    """Tests for health check endpoint."""

    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "payment-processor"


class TestCurrencyEndpoints:
    """Tests for currency detection and management endpoints."""

    @pytest.mark.asyncio
    async def test_detect_currency_us(self, client, setup_database):
        response = client.post(
            "/payments/detect-currency",
            json={"user_id": "user-1", "country_code": "US"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["currency_code"] == "USD"
        assert data["currency_name"] == "US Dollar"
        assert data["user_id"] == "user-1"

    @pytest.mark.asyncio
    async def test_detect_currency_germany(self, client, setup_database):
        response = client.post(
            "/payments/detect-currency",
            json={"user_id": "user-2", "country_code": "DE"},
        )
        assert response.status_code == 200
        assert response.json()["currency_code"] == "EUR"

    @pytest.mark.asyncio
    async def test_detect_currency_updates_existing(self, client, setup_database):
        # First detection
        client.post(
            "/payments/detect-currency",
            json={"user_id": "user-3", "country_code": "US"},
        )
        # Update to new country
        response = client.post(
            "/payments/detect-currency",
            json={"user_id": "user-3", "country_code": "GB"},
        )
        assert response.status_code == 200
        assert response.json()["currency_code"] == "GBP"

    @pytest.mark.asyncio
    async def test_switch_currency_zone(self, client, setup_database):
        # First detect
        client.post(
            "/payments/detect-currency",
            json={"user_id": "user-4", "country_code": "US"},
        )
        # Switch as traveler
        response = client.post(
            "/payments/switch-currency",
            json={"user_id": "user-4", "new_country_code": "JP"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["currency_code"] == "JPY"
        assert data["country_code"] == "JP"

    @pytest.mark.asyncio
    async def test_switch_currency_no_existing_zone(self, client, setup_database):
        response = client.post(
            "/payments/switch-currency",
            json={"user_id": "nonexistent", "new_country_code": "JP"},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_user_currency(self, client, setup_database):
        client.post(
            "/payments/detect-currency",
            json={"user_id": "user-5", "country_code": "IN"},
        )
        response = client.get("/payments/user-currency/user-5")
        assert response.status_code == 200
        assert response.json()["currency_code"] == "INR"

    @pytest.mark.asyncio
    async def test_get_user_currency_not_found(self, client, setup_database):
        response = client.get("/payments/user-currency/nonexistent")
        assert response.status_code == 404

    def test_get_exchange_rates(self, client):
        response = client.get("/payments/exchange-rates")
        assert response.status_code == 200
        data = response.json()
        assert data["base_currency"] == "USD"
        assert len(data["rates"]) == 9  # 10 currencies minus USD


class TestPaymentProcessing:
    """Tests for payment processing endpoints."""

    @pytest.mark.asyncio
    async def test_process_payment_usd(self, client, setup_database):
        response = client.post(
            "/payments/process",
            json={
                "booking_id": "booking-1",
                "customer_id": "customer-1",
                "local_currency": "USD",
                "local_amount": 25.50,
                "payment_method": "card",
                "payment_gateway": "stripe",
                "card_info": {
                    "card_token": "tok_test123",
                    "card_last_four": "4242",
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "completed"
        assert data["local_currency"] == "USD"
        assert data["local_amount"] == 25.50
        assert data["base_currency"] == "USD"
        assert data["base_amount"] == 25.50
        assert data["exchange_rate"] == 1.0

    @pytest.mark.asyncio
    async def test_process_payment_eur(self, client, setup_database):
        response = client.post(
            "/payments/process",
            json={
                "booking_id": "booking-2",
                "customer_id": "customer-2",
                "local_currency": "EUR",
                "local_amount": 50.0,
                "payment_method": "card",
                "payment_gateway": "adyen",
                "card_info": {
                    "card_token": "tok_test456",
                    "card_last_four": "1234",
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "completed"
        assert data["local_currency"] == "EUR"
        assert data["base_currency"] == "USD"
        # EUR to USD conversion
        assert data["base_amount"] > 0
        assert data["exchange_rate"] > 0

    @pytest.mark.asyncio
    async def test_process_payment_wallet(self, client, setup_database):
        response = client.post(
            "/payments/process",
            json={
                "booking_id": "booking-3",
                "customer_id": "customer-3",
                "local_currency": "GBP",
                "local_amount": 30.0,
                "payment_method": "wallet",
                "payment_gateway": "stripe",
            },
        )
        assert response.status_code == 200
        assert response.json()["status"] == "completed"

    @pytest.mark.asyncio
    async def test_process_payment_unsupported_currency(self, client, setup_database):
        response = client.post(
            "/payments/process",
            json={
                "booking_id": "booking-4",
                "customer_id": "customer-4",
                "local_currency": "XYZ",
                "local_amount": 10.0,
                "payment_method": "card",
                "payment_gateway": "stripe",
            },
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_process_payment_dual_currency_storage(self, client, setup_database):
        response = client.post(
            "/payments/process",
            json={
                "booking_id": "booking-5",
                "customer_id": "customer-5",
                "local_currency": "JPY",
                "local_amount": 5000.0,
                "payment_method": "card",
                "payment_gateway": "stripe",
                "card_info": {
                    "card_token": "tok_jpy",
                    "card_last_four": "9999",
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["local_currency"] == "JPY"
        assert data["base_currency"] == "USD"
        assert data["local_amount"] == 5000.0
        # JPY to USD should be much less
        assert data["base_amount"] < data["local_amount"]


class TestPaymentHistory:
    """Tests for payment history endpoints."""

    async def _create_test_payments(self, client, customer_id="cust-hist-1"):
        """Helper to create test payment records."""
        for i in range(3):
            client.post(
                "/payments/process",
                json={
                    "booking_id": f"booking-hist-{i}",
                    "customer_id": customer_id,
                    "local_currency": "USD",
                    "local_amount": 10.0 * (i + 1),
                    "payment_method": "card",
                    "payment_gateway": "stripe",
                    "card_info": {"card_token": f"tok_{i}", "card_last_four": f"000{i}"},
                },
            )

    @pytest.mark.asyncio
    async def test_get_payment_history(self, client, setup_database):
        await self._create_test_payments(client)
        response = client.get("/payments/history", params={"customer_id": "cust-hist-1"})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        assert len(data["transactions"]) == 3

    @pytest.mark.asyncio
    async def test_get_payment_history_empty(self, client, setup_database):
        response = client.get("/payments/history", params={"customer_id": "no-one"})
        assert response.status_code == 200
        assert response.json()["total"] == 0

    @pytest.mark.asyncio
    async def test_get_payment_history_with_status_filter(self, client, setup_database):
        await self._create_test_payments(client)
        response = client.get(
            "/payments/history",
            params={"customer_id": "cust-hist-1", "status": "completed"},
        )
        assert response.status_code == 200
        assert response.json()["total"] == 3

    @pytest.mark.asyncio
    async def test_get_payment_history_pagination(self, client, setup_database):
        await self._create_test_payments(client)
        response = client.get(
            "/payments/history",
            params={"customer_id": "cust-hist-1", "limit": 2, "offset": 0},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        assert len(data["transactions"]) == 2
        assert data["limit"] == 2

    @pytest.mark.asyncio
    async def test_export_transactions_csv(self, client, setup_database):
        await self._create_test_payments(client, customer_id="cust-export")
        response = client.get(
            "/payments/export",
            params={"customer_id": "cust-export", "format": "csv"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["format"] == "csv"
        assert data["record_count"] == 3
        assert "Transaction ID" in data["data"]

    @pytest.mark.asyncio
    async def test_export_transactions_empty(self, client, setup_database):
        response = client.get(
            "/payments/export",
            params={"customer_id": "nobody", "format": "csv"},
        )
        assert response.status_code == 200
        assert response.json()["record_count"] == 0

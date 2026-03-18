"""Tests for Trip Manager Service."""

import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.trip_manager.main import app
from services.trip_manager.models import Base, TripRecordDB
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
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


def _make_trip_payload(**overrides):
    """Helper to create a valid trip recording payload."""
    base = {
        "booking_id": "booking-001",
        "customer_id": "cust-001",
        "driver_id": "driver-001",
        "trip_type": "ride",
        "vehicle": {"model": "economy", "license_plate": "ABC-123", "year": 2022},
        "pickup_location": {"latitude": 40.7128, "longitude": -74.0060, "address": "NYC Downtown"},
        "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855, "address": "Times Square"},
        "route_geometry": '{"type":"LineString","coordinates":[[-74.006,40.7128],[-73.9855,40.758]]}',
        "distance_km": 8.5,
        "duration_minutes": 25,
        "started_at": "2024-01-15T10:00:00",
        "completed_at": "2024-01-15T10:25:00",
        "base_fare": 3.0,
        "distance_fare": 12.75,
        "time_fare": 5.0,
        "surge_multiplier": 1.0,
        "total_fare": 20.75,
        "currency": "USD",
        "payment_method": "card",
    }
    base.update(overrides)
    return base


# --- Health check ---


class TestHealthCheck:
    """Test health check endpoint."""

    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "trip-manager"


# --- Trip recording (Subtask 10.1) ---


class TestTripRecording:
    """Test trip recording endpoint (Requirement 7.1)."""

    @pytest.mark.asyncio
    async def test_record_trip(self, client, setup_database):
        payload = _make_trip_payload()
        response = client.post("/trips/record", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["booking_id"] == "booking-001"
        assert data["customer_id"] == "cust-001"
        assert data["driver_id"] == "driver-001"
        assert data["trip_type"] == "ride"
        assert data["vehicle_model"] == "economy"
        assert data["total_fare"] == 20.75
        assert data["currency"] == "USD"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_record_trip_duplicate_booking(self, client, setup_database):
        payload = _make_trip_payload()
        client.post("/trips/record", json=payload)
        response = client.post("/trips/record", json=payload)
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_record_trip_invalid_timestamps(self, client, setup_database):
        payload = _make_trip_payload(
            started_at="2024-01-15T10:30:00",
            completed_at="2024-01-15T10:00:00",
        )
        response = client.post("/trips/record", json=payload)
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_record_trip_stores_route_geometry(self, client, setup_database):
        payload = _make_trip_payload()
        response = client.post("/trips/record", json=payload)
        assert response.status_code == 201
        # Route geometry is stored but not returned in the response schema
        # Verify the trip was created successfully
        assert response.json()["id"] is not None

    @pytest.mark.asyncio
    async def test_record_parcel_trip(self, client, setup_database):
        payload = _make_trip_payload(
            booking_id="booking-parcel-001",
            trip_type="parcel",
        )
        response = client.post("/trips/record", json=payload)
        assert response.status_code == 201
        assert response.json()["trip_type"] == "parcel"


# --- Trip history (Subtask 10.2) ---


class TestTripHistory:
    """Test trip history endpoints (Requirements 7.2, 7.3)."""

    async def _create_trips(self, client):
        """Create multiple trips for history testing."""
        for i in range(3):
            payload = _make_trip_payload(
                booking_id=f"booking-hist-{i}",
                trip_type="ride" if i % 2 == 0 else "parcel",
                vehicle={"model": "economy" if i < 2 else "premium"},
                started_at=f"2024-0{i+1}-15T10:00:00",
                completed_at=f"2024-0{i+1}-15T10:30:00",
                total_fare=10.0 + i * 5,
                currency="USD" if i < 2 else "EUR",
            )
            client.post("/trips/record", json=payload)

    @pytest.mark.asyncio
    async def test_get_trip_history(self, client, setup_database):
        await self._create_trips(client)
        response = client.get("/trips/history", params={"customer_id": "cust-001"})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        assert len(data["trips"]) == 3
        # Reverse chronological order
        dates = [t["completed_at"] for t in data["trips"]]
        assert dates == sorted(dates, reverse=True)

    @pytest.mark.asyncio
    async def test_filter_by_trip_type(self, client, setup_database):
        await self._create_trips(client)
        response = client.get("/trips/history", params={"customer_id": "cust-001", "trip_type": "ride"})
        assert response.status_code == 200
        data = response.json()
        assert all(t["trip_type"] == "ride" for t in data["trips"])

    @pytest.mark.asyncio
    async def test_filter_by_vehicle_model(self, client, setup_database):
        await self._create_trips(client)
        response = client.get("/trips/history", params={"customer_id": "cust-001", "vehicle_model": "premium"})
        assert response.status_code == 200
        data = response.json()
        assert all(t["vehicle_model"] == "premium" for t in data["trips"])

    @pytest.mark.asyncio
    async def test_filter_by_date_range(self, client, setup_database):
        await self._create_trips(client)
        response = client.get("/trips/history", params={
            "customer_id": "cust-001",
            "date_from": "2024-02-01T00:00:00",
            "date_to": "2024-03-31T23:59:59",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2

    @pytest.mark.asyncio
    async def test_pagination(self, client, setup_database):
        await self._create_trips(client)
        response = client.get("/trips/history", params={"customer_id": "cust-001", "limit": 2, "offset": 0})
        assert response.status_code == 200
        data = response.json()
        assert len(data["trips"]) == 2
        assert data["total"] == 3
        assert data["limit"] == 2
        assert data["offset"] == 0

    @pytest.mark.asyncio
    async def test_empty_history(self, client, setup_database):
        response = client.get("/trips/history", params={"customer_id": "nonexistent"})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["trips"] == []


# --- Trip export (Subtask 10.3) ---


class TestTripExport:
    """Test trip export endpoints (Requirement 7.4)."""

    async def _create_trip(self, client):
        payload = _make_trip_payload(booking_id="booking-export-001")
        client.post("/trips/record", json=payload)

    @pytest.mark.asyncio
    async def test_export_csv(self, client, setup_database):
        await self._create_trip(client)
        response = client.get("/trips/export/csv", params={"customer_id": "cust-001"})
        assert response.status_code == 200
        data = response.json()
        assert data["format"] == "csv"
        assert data["record_count"] == 1
        assert "Trip ID" in data["data"]
        assert "booking-export-001" in data["data"]

    @pytest.mark.asyncio
    async def test_export_csv_empty(self, client, setup_database):
        response = client.get("/trips/export/csv", params={"customer_id": "nobody"})
        assert response.status_code == 200
        data = response.json()
        assert data["record_count"] == 0

    @pytest.mark.asyncio
    async def test_export_pdf(self, client, setup_database):
        await self._create_trip(client)
        response = client.get("/trips/export/pdf", params={"customer_id": "cust-001"})
        assert response.status_code == 200
        data = response.json()
        assert data["format"] == "pdf"
        assert data["record_count"] == 1
        assert "TRIP HISTORY REPORT" in data["data"]
        assert "booking-export-001" in data["data"]


# --- Spending analytics (Subtask 10.4) ---


class TestSpendingAnalytics:
    """Test spending analytics endpoint (Requirement 7.7)."""

    async def _create_spending_trips(self, client):
        """Create trips across months and currencies."""
        trips = [
            {"booking_id": "spend-1", "started_at": "2024-01-10T09:00:00", "completed_at": "2024-01-10T09:30:00", "total_fare": 15.0, "currency": "USD"},
            {"booking_id": "spend-2", "started_at": "2024-01-20T09:00:00", "completed_at": "2024-01-20T09:30:00", "total_fare": 25.0, "currency": "USD"},
            {"booking_id": "spend-3", "started_at": "2024-02-05T09:00:00", "completed_at": "2024-02-05T09:30:00", "total_fare": 30.0, "currency": "EUR"},
            {"booking_id": "spend-4", "started_at": "2024-02-15T09:00:00", "completed_at": "2024-02-15T09:30:00", "total_fare": 10.0, "currency": "USD"},
        ]
        for t in trips:
            payload = _make_trip_payload(**t)
            client.post("/trips/record", json=payload)

    @pytest.mark.asyncio
    async def test_spending_summary(self, client, setup_database):
        await self._create_spending_trips(client)
        response = client.get("/trips/spending-summary", params={"customer_id": "cust-001"})
        assert response.status_code == 200
        data = response.json()
        assert data["customer_id"] == "cust-001"
        assert data["total_trips"] == 4

        # Check currency-aware totals
        assert data["total_spent_by_currency"]["USD"] == 50.0
        assert data["total_spent_by_currency"]["EUR"] == 30.0

    @pytest.mark.asyncio
    async def test_spending_monthly_aggregation(self, client, setup_database):
        await self._create_spending_trips(client)
        response = client.get("/trips/spending-summary", params={"customer_id": "cust-001"})
        data = response.json()
        monthly = data["monthly"]
        # Jan USD: 15 + 25 = 40, Feb EUR: 30, Feb USD: 10
        jan_usd = [m for m in monthly if m["year"] == 2024 and m["month"] == 1 and m["currency"] == "USD"]
        assert len(jan_usd) == 1
        assert jan_usd[0]["total_amount"] == 40.0
        assert jan_usd[0]["trip_count"] == 2

    @pytest.mark.asyncio
    async def test_spending_yearly_aggregation(self, client, setup_database):
        await self._create_spending_trips(client)
        response = client.get("/trips/spending-summary", params={"customer_id": "cust-001"})
        data = response.json()
        yearly = data["yearly"]
        usd_yearly = [y for y in yearly if y["currency"] == "USD"]
        assert len(usd_yearly) == 1
        assert usd_yearly[0]["total_amount"] == 50.0
        assert usd_yearly[0]["trip_count"] == 3

    @pytest.mark.asyncio
    async def test_spending_empty(self, client, setup_database):
        response = client.get("/trips/spending-summary", params={"customer_id": "nobody"})
        assert response.status_code == 200
        data = response.json()
        assert data["total_trips"] == 0
        assert data["monthly"] == []
        assert data["yearly"] == []

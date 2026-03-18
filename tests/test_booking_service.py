"""Tests for Booking System Service."""

import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.booking.main import app
from services.booking.models import (
    Base,
    BookingDB,
    CommunicationChannelDB,
    CommunicationMessageDB,
    DriverLocationDB,
    ParcelTrackingDB,
)
from services.booking.booking_utils import (
    estimate_arrival_minutes,
    estimate_price,
    find_nearest_driver,
    generate_tracking_code,
    haversine_distance,
)
from shared.database.base import get_db
from shared.models.enums import BookingStatus, TripType, VehicleModel, ParcelSize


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


@pytest.fixture
async def seed_drivers(setup_database):
    """Seed driver locations for testing."""
    async with async_test_session_factory() as session:
        drivers = [
            DriverLocationDB(
                driver_id="driver-1",
                latitude=40.7128,
                longitude=-74.0060,
                is_available=True,
                is_verified=True,
                vehicle_model=VehicleModel.ECONOMY.value,
            ),
            DriverLocationDB(
                driver_id="driver-2",
                latitude=40.7580,
                longitude=-73.9855,
                is_available=True,
                is_verified=True,
                vehicle_model=VehicleModel.STANDARD.value,
            ),
            DriverLocationDB(
                driver_id="driver-3",
                latitude=40.7484,
                longitude=-73.9857,
                is_available=True,
                is_verified=True,
                vehicle_model=VehicleModel.PREMIUM.value,
            ),
            DriverLocationDB(
                driver_id="driver-4",
                latitude=40.7300,
                longitude=-73.9950,
                is_available=False,
                is_verified=True,
                vehicle_model=VehicleModel.ECONOMY.value,
            ),
        ]
        for d in drivers:
            session.add(d)
        await session.commit()


# --- Utility function tests ---

class TestBookingUtils:
    """Tests for booking utility functions."""

    def test_haversine_distance_same_point(self):
        """Distance between same point should be 0."""
        assert haversine_distance(40.7128, -74.0060, 40.7128, -74.0060) == 0.0

    def test_haversine_distance_known_points(self):
        """Test distance between NYC and LA is roughly correct."""
        dist = haversine_distance(40.7128, -74.0060, 34.0522, -118.2437)
        assert 3900 < dist < 4000  # ~3944 km

    def test_estimate_price_economy(self):
        """Test economy pricing."""
        price = estimate_price(VehicleModel.ECONOMY, 10.0)
        assert price == 15.0  # 5.0 base + 1.0 * 10

    def test_estimate_price_premium(self):
        """Test premium pricing."""
        price = estimate_price(VehicleModel.PREMIUM, 10.0)
        assert price == 40.0  # 15.0 base + 2.5 * 10

    def test_estimate_price_with_parcel_size(self):
        """Test pricing with parcel size multiplier."""
        price = estimate_price(VehicleModel.ECONOMY, 10.0, parcel_size="large")
        assert price == 30.0  # (5.0 + 10.0) * 2.0

    def test_estimate_arrival_minutes(self):
        """Test arrival time estimation."""
        minutes = estimate_arrival_minutes(15.0, avg_speed_kmh=30.0)
        assert minutes == 30

    def test_estimate_arrival_minutes_minimum(self):
        """Very short distances should return at least 1 minute."""
        minutes = estimate_arrival_minutes(0.1, avg_speed_kmh=60.0)
        assert minutes >= 1

    def test_generate_tracking_code_format(self):
        """Tracking code should match PKG-XXXXXXXX format."""
        code = generate_tracking_code()
        assert code.startswith("PKG-")
        assert len(code) == 12  # PKG- + 8 chars

    def test_generate_tracking_code_unique(self):
        """Generated tracking codes should be unique."""
        codes = {generate_tracking_code() for _ in range(100)}
        assert len(codes) == 100

    def test_find_nearest_driver(self):
        """Test nearest driver selection."""
        drivers = [
            ("d1", 40.7128, -74.0060),
            ("d2", 40.7580, -73.9855),
            ("d3", 41.0000, -74.5000),
        ]
        nearest = find_nearest_driver(40.7130, -74.0062, drivers)
        assert nearest == "d1"

    def test_find_nearest_driver_empty(self):
        """No drivers returns None."""
        assert find_nearest_driver(40.0, -74.0, []) is None


# --- Health check ---

class TestHealthCheck:
    """Test health check endpoint."""

    def test_health_check(self, client):
        """Test health check returns healthy status."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy", "service": "booking"}


# --- Vehicle booking endpoints (6.1, 6.2) ---

class TestVehicleBooking:
    """Tests for vehicle booking endpoints."""

    @pytest.mark.asyncio
    async def test_get_available_vehicles(self, client, seed_drivers):
        """Test listing available vehicles with pricing and ETA."""
        response = client.get(
            "/bookings/available-vehicles",
            params={
                "pickup_lat": 40.7128,
                "pickup_lon": -74.0060,
                "dropoff_lat": 40.7580,
                "dropoff_lon": -73.9855,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "vehicles" in data
        assert len(data["vehicles"]) == 3  # economy, standard, premium
        for v in data["vehicles"]:
            assert "vehicle_model" in v
            assert "estimated_price" in v
            assert v["estimated_price"] > 0
            assert "estimated_arrival_minutes" in v
            assert "available_drivers" in v

    @pytest.mark.asyncio
    async def test_create_vehicle_booking_with_driver(self, client, seed_drivers):
        """Test creating a vehicle booking assigns nearest driver."""
        response = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["status"] == "confirmed"
        assert data["driver_id"] == "driver-1"
        assert data["trip_type"] == "ride"
        assert data["estimated_price"] > 0

    @pytest.mark.asyncio
    async def test_create_vehicle_booking_no_driver(self, client, setup_database):
        """Test booking stays pending when no drivers available."""
        response = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["status"] == "pending"
        assert data["driver_id"] is None

    @pytest.mark.asyncio
    async def test_get_booking(self, client, seed_drivers):
        """Test getting booking by ID."""
        create_resp = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        booking_id = create_resp.json()["id"]

        response = client.get(f"/bookings/{booking_id}")
        assert response.status_code == 200
        assert response.json()["id"] == booking_id

    @pytest.mark.asyncio
    async def test_get_booking_not_found(self, client, setup_database):
        """Test 404 for nonexistent booking."""
        response = client.get("/bookings/nonexistent-id")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_cancel_booking(self, client, seed_drivers):
        """Test cancelling a booking."""
        create_resp = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        booking_id = create_resp.json()["id"]

        response = client.post(
            f"/bookings/{booking_id}/cancel",
            json={"reason": "Changed my mind"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_completed_booking_fails(self, client, seed_drivers):
        """Test cannot cancel a completed booking."""
        create_resp = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        booking_id = create_resp.json()["id"]

        # Start and complete the trip
        client.post(f"/bookings/{booking_id}/start")
        client.post(f"/bookings/{booking_id}/complete")

        response = client.post(
            f"/bookings/{booking_id}/cancel",
            json={"reason": "Too late"},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_booking_lifecycle(self, client, seed_drivers):
        """Test full booking lifecycle: create -> start -> complete."""
        # Create
        create_resp = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        booking_id = create_resp.json()["id"]
        assert create_resp.json()["status"] == "confirmed"

        # Start
        start_resp = client.post(f"/bookings/{booking_id}/start")
        assert start_resp.status_code == 200
        assert start_resp.json()["status"] == "active"

        # Complete
        complete_resp = client.post(f"/bookings/{booking_id}/complete")
        assert complete_resp.status_code == 200
        assert complete_resp.json()["status"] == "completed"

    @pytest.mark.asyncio
    async def test_retry_assignment_with_alternatives(self, client, seed_drivers):
        """Test retry assignment suggests alternative vehicles when no driver for selected model."""
        # Create booking for a model with no available drivers after first one is taken
        # First, take the economy driver
        client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-a",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )

        # Now create another economy booking - no economy drivers left
        create_resp = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-b",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        booking_id = create_resp.json()["id"]
        assert create_resp.json()["status"] == "pending"

        # Retry assignment
        retry_resp = client.post(f"/bookings/{booking_id}/retry-assignment")
        assert retry_resp.status_code == 200
        data = retry_resp.json()
        assert data["status"] == "pending"
        assert data["alternative_vehicles"] is not None
        assert len(data["alternative_vehicles"]) > 0


# --- Parcel delivery endpoints (6.3, 6.4) ---

class TestParcelDelivery:
    """Tests for parcel delivery booking endpoints."""

    @pytest.mark.asyncio
    async def test_create_parcel_booking(self, client, setup_database):
        """Test creating a parcel delivery booking."""
        response = client.post(
            "/bookings/parcel",
            json={
                "customer_id": "customer-1",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "delivery_location": {"latitude": 40.7580, "longitude": -73.9855},
                "parcel_details": {
                    "size": "medium",
                    "weight_kg": 5.0,
                    "description": "Books",
                    "recipient_name": "Jane Doe",
                    "recipient_phone": "+1234567890",
                },
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["trip_type"] == "parcel"
        assert data["tracking_code"] is not None
        assert data["tracking_code"].startswith("PKG-")
        assert data["estimated_price"] > 0

    @pytest.mark.asyncio
    async def test_parcel_weight_limit(self, client, setup_database):
        """Test 50kg weight limit validation."""
        response = client.post(
            "/bookings/parcel",
            json={
                "customer_id": "customer-1",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "delivery_location": {"latitude": 40.7580, "longitude": -73.9855},
                "parcel_details": {
                    "size": "large",
                    "weight_kg": 51.0,
                    "description": "Heavy item",
                    "recipient_name": "Jane Doe",
                    "recipient_phone": "+1234567890",
                },
            },
        )
        assert response.status_code == 422  # Pydantic validation

    @pytest.mark.asyncio
    async def test_track_parcel(self, client, setup_database):
        """Test parcel tracking by tracking code."""
        create_resp = client.post(
            "/bookings/parcel",
            json={
                "customer_id": "customer-1",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "delivery_location": {"latitude": 40.7580, "longitude": -73.9855},
                "parcel_details": {
                    "size": "small",
                    "weight_kg": 2.0,
                    "description": "Documents",
                    "recipient_name": "Jane Doe",
                    "recipient_phone": "+1234567890",
                },
            },
        )
        tracking_code = create_resp.json()["tracking_code"]

        response = client.get(f"/bookings/track/{tracking_code}")
        assert response.status_code == 200
        data = response.json()
        assert data["tracking_code"] == tracking_code
        assert data["current_status"] == "booked"
        assert len(data["updates"]) == 1

    @pytest.mark.asyncio
    async def test_track_parcel_not_found(self, client, setup_database):
        """Test tracking with invalid code returns 404."""
        response = client.get("/bookings/track/PKG-INVALID1")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_parcel_pickup_confirmation(self, client, setup_database):
        """Test confirming parcel pickup."""
        create_resp = client.post(
            "/bookings/parcel",
            json={
                "customer_id": "customer-1",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "delivery_location": {"latitude": 40.7580, "longitude": -73.9855},
                "parcel_details": {
                    "size": "small",
                    "weight_kg": 1.0,
                    "description": "Letter",
                    "recipient_name": "Jane Doe",
                    "recipient_phone": "+1234567890",
                },
            },
        )
        booking_id = create_resp.json()["id"]

        response = client.post(
            f"/bookings/{booking_id}/pickup",
            json={"driver_id": "driver-1"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "active"

    @pytest.mark.asyncio
    async def test_parcel_delivery_confirmation(self, client, setup_database):
        """Test confirming parcel delivery with photo proof."""
        create_resp = client.post(
            "/bookings/parcel",
            json={
                "customer_id": "customer-1",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "delivery_location": {"latitude": 40.7580, "longitude": -73.9855},
                "parcel_details": {
                    "size": "small",
                    "weight_kg": 1.0,
                    "description": "Package",
                    "recipient_name": "Jane Doe",
                    "recipient_phone": "+1234567890",
                },
            },
        )
        booking_id = create_resp.json()["id"]

        # Pickup first
        client.post(
            f"/bookings/{booking_id}/pickup",
            json={"driver_id": "driver-1"},
        )

        # Deliver
        response = client.post(
            f"/bookings/{booking_id}/deliver",
            json={
                "driver_id": "driver-1",
                "photo_proof_url": "https://storage.example.com/proof/123.jpg",
            },
        )
        assert response.status_code == 200
        assert response.json()["status"] == "completed"

    @pytest.mark.asyncio
    async def test_parcel_full_tracking_lifecycle(self, client, setup_database):
        """Test full parcel tracking lifecycle: booked -> picked_up -> delivered."""
        create_resp = client.post(
            "/bookings/parcel",
            json={
                "customer_id": "customer-1",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "delivery_location": {"latitude": 40.7580, "longitude": -73.9855},
                "parcel_details": {
                    "size": "medium",
                    "weight_kg": 3.0,
                    "description": "Gift box",
                    "recipient_name": "Jane Doe",
                    "recipient_phone": "+1234567890",
                },
            },
        )
        booking_id = create_resp.json()["id"]
        tracking_code = create_resp.json()["tracking_code"]

        # Pickup
        client.post(f"/bookings/{booking_id}/pickup", json={"driver_id": "driver-1"})

        # Deliver
        client.post(
            f"/bookings/{booking_id}/deliver",
            json={"driver_id": "driver-1", "photo_proof_url": "https://example.com/photo.jpg"},
        )

        # Check tracking
        track_resp = client.get(f"/bookings/track/{tracking_code}")
        assert track_resp.status_code == 200
        data = track_resp.json()
        assert data["current_status"] == "delivered"
        assert len(data["updates"]) == 3  # booked, picked_up, delivered


# --- Communication channel endpoints (6.5) ---

class TestCommunicationChannel:
    """Tests for anonymous communication channel endpoints."""

    async def _create_confirmed_booking(self, client, seed_drivers):
        """Helper to create a confirmed booking with a driver."""
        resp = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        return resp.json()

    @pytest.mark.asyncio
    async def test_create_channel(self, client, seed_drivers):
        """Test creating a communication channel for a confirmed booking."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        assert booking["status"] == "confirmed"

        response = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["booking_id"] == booking["id"]
        assert data["customer_id"] == "customer-1"
        assert data["driver_id"] == booking["driver_id"]
        assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_create_channel_duplicate(self, client, seed_drivers):
        """Test cannot create duplicate channel for same booking."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        client.post("/communication/channels", params={"booking_id": booking["id"]})

        response = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_create_channel_pending_booking_fails(self, client, setup_database):
        """Test cannot create channel for pending booking."""
        booking_resp = client.post(
            "/bookings/vehicle",
            json={
                "customer_id": "customer-1",
                "vehicle_model": "economy",
                "pickup_location": {"latitude": 40.7128, "longitude": -74.0060},
                "dropoff_location": {"latitude": 40.7580, "longitude": -73.9855},
            },
        )
        booking_id = booking_resp.json()["id"]
        assert booking_resp.json()["status"] == "pending"

        response = client.post(
            "/communication/channels",
            params={"booking_id": booking_id},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_send_message(self, client, seed_drivers):
        """Test sending a message in a channel."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        channel_resp = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        channel_id = channel_resp.json()["id"]

        response = client.post(
            f"/communication/channels/{channel_id}/messages",
            json={
                "sender_id": "customer-1",
                "message_type": "text",
                "content": "I am at the corner",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["sender_role"] == "customer"
        assert data["content"] == "I am at the corner"

    @pytest.mark.asyncio
    async def test_send_message_unauthorized_sender(self, client, seed_drivers):
        """Test message from non-participant is rejected."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        channel_resp = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        channel_id = channel_resp.json()["id"]

        response = client.post(
            f"/communication/channels/{channel_id}/messages",
            json={
                "sender_id": "stranger-1",
                "message_type": "text",
                "content": "Hello",
            },
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_get_messages(self, client, seed_drivers):
        """Test retrieving messages from a channel."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        channel_resp = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        channel_id = channel_resp.json()["id"]

        # Send two messages
        client.post(
            f"/communication/channels/{channel_id}/messages",
            json={"sender_id": "customer-1", "content": "Hello driver"},
        )
        client.post(
            f"/communication/channels/{channel_id}/messages",
            json={"sender_id": booking["driver_id"], "content": "On my way"},
        )

        response = client.get(f"/communication/channels/{channel_id}/messages")
        assert response.status_code == 200
        messages = response.json()
        assert len(messages) == 2
        assert messages[0]["sender_role"] == "customer"
        assert messages[1]["sender_role"] == "driver"

    @pytest.mark.asyncio
    async def test_close_channel(self, client, seed_drivers):
        """Test closing a communication channel."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        channel_resp = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        channel_id = channel_resp.json()["id"]

        response = client.post(f"/communication/channels/{channel_id}/close")
        assert response.status_code == 200
        assert response.json()["is_active"] is False

    @pytest.mark.asyncio
    async def test_send_message_closed_channel(self, client, seed_drivers):
        """Test cannot send message on closed channel."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        channel_resp = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        channel_id = channel_resp.json()["id"]

        # Close channel
        client.post(f"/communication/channels/{channel_id}/close")

        # Try to send message
        response = client.post(
            f"/communication/channels/{channel_id}/messages",
            json={"sender_id": "customer-1", "content": "Hello"},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_auto_close_expired_channels(self, client, seed_drivers):
        """Test auto-closing expired channels."""
        booking = await self._create_confirmed_booking(client, seed_drivers)
        channel_resp = client.post(
            "/communication/channels",
            params={"booking_id": booking["id"]},
        )
        channel_id = channel_resp.json()["id"]

        # Manually set auto_close_at to the past
        async with async_test_session_factory() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(CommunicationChannelDB).where(
                    CommunicationChannelDB.id == channel_id
                )
            )
            channel = result.scalar_one()
            channel.auto_close_at = datetime.utcnow() - timedelta(hours=1)
            await session.commit()

        response = client.post("/communication/channels/auto-close")
        assert response.status_code == 200
        assert response.json()["closed_count"] == 1

        # Verify channel is closed
        get_resp = client.get(f"/communication/channels/{channel_id}")
        assert get_resp.json()["is_active"] is False

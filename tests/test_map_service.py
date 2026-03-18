"""Tests for Map Service."""

import pytest
from datetime import datetime
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.map.main import app
from services.map.models import Base, DriverLocationHistoryDB, RouteDB, ETADB
from services.map.map_utils import (
    haversine_distance,
    estimate_duration_minutes,
    detect_route_deviation,
    generate_route_geometry,
    get_traffic_condition,
    driver_location_store,
    customer_location_store,
    DefaultMappingAPI,
    get_mapping_api,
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
    yield
    # Clean up in-memory stores
    driver_location_store._locations.clear()
    customer_location_store._locations.clear()
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


# --- Utility function tests ---


class TestHaversineDistance:
    """Test haversine distance calculations."""

    def test_same_point_zero_distance(self):
        d = haversine_distance(40.7128, -74.0060, 40.7128, -74.0060)
        assert d == 0.0

    def test_known_distance_ny_to_la(self):
        # NY to LA is roughly 3944 km
        d = haversine_distance(40.7128, -74.0060, 34.0522, -118.2437)
        assert 3900 < d < 4000

    def test_short_distance(self):
        # Two nearby points
        d = haversine_distance(40.7128, -74.0060, 40.7130, -74.0062)
        assert d < 1.0  # Less than 1 km


class TestEstimateDuration:
    """Test duration estimation."""

    def test_light_traffic(self):
        duration = estimate_duration_minutes(50.0, "light")
        assert duration == 60  # 50km at 50km/h = 60 min

    def test_heavy_traffic(self):
        duration = estimate_duration_minutes(20.0, "heavy")
        assert duration == 60  # 20km at 20km/h = 60 min

    def test_moderate_traffic(self):
        duration = estimate_duration_minutes(35.0, "moderate")
        assert duration == 60  # 35km at 35km/h = 60 min

    def test_zero_distance(self):
        duration = estimate_duration_minutes(0.0, "light")
        assert duration == 1  # Minimum 1 minute

    def test_unknown_traffic(self):
        duration = estimate_duration_minutes(35.0, "unknown")
        assert duration == 60


class TestRouteDeviation:
    """Test route deviation detection."""

    def test_no_deviation_on_route(self):
        route_points = [(40.7128, -74.0060), (40.7580, -73.9855)]
        detected, distance = detect_route_deviation(40.7128, -74.0060, route_points)
        assert not detected
        assert distance is not None
        assert distance < 500.0

    def test_deviation_far_from_route(self):
        route_points = [(40.7128, -74.0060), (40.7580, -73.9855)]
        # Point far from route (London)
        detected, distance = detect_route_deviation(51.5074, -0.1278, route_points)
        assert detected
        assert distance > 500.0

    def test_empty_route_no_deviation(self):
        detected, distance = detect_route_deviation(40.7128, -74.0060, [])
        assert not detected
        assert distance is None

    def test_deviation_at_threshold(self):
        # Point exactly at origin - no deviation
        route_points = [(40.7128, -74.0060)]
        detected, distance = detect_route_deviation(40.7128, -74.0060, route_points)
        assert not detected


class TestRouteGeometry:
    """Test route geometry generation."""

    def test_generates_points(self):
        geometry = generate_route_geometry(40.7128, -74.0060, 40.7580, -73.9855)
        points = geometry.split(";")
        assert len(points) == 6  # 5 steps + 1

    def test_starts_at_origin(self):
        geometry = generate_route_geometry(40.7128, -74.0060, 40.7580, -73.9855)
        first_point = geometry.split(";")[0]
        lat, lon = first_point.split(",")
        assert abs(float(lat) - 40.7128) < 0.001

    def test_ends_at_destination(self):
        geometry = generate_route_geometry(40.7128, -74.0060, 40.7580, -73.9855)
        last_point = geometry.split(";")[-1]
        lat, lon = last_point.split(",")
        assert abs(float(lat) - 40.7580) < 0.001


class TestTrafficCondition:
    """Test traffic condition determination."""

    def test_rush_hour_morning(self):
        assert get_traffic_condition(8) == "heavy"

    def test_rush_hour_evening(self):
        assert get_traffic_condition(18) == "heavy"

    def test_midday_moderate(self):
        assert get_traffic_condition(12) == "moderate"

    def test_late_night_light(self):
        assert get_traffic_condition(3) == "light"


class TestMappingAPI:
    """Test the mapping API abstraction."""

    @pytest.mark.asyncio
    async def test_calculate_route(self):
        api = DefaultMappingAPI()
        result = await api.calculate_route(40.7128, -74.0060, 40.7580, -73.9855)
        assert result.success
        assert result.distance_km > 0
        assert result.duration_minutes > 0
        assert result.route_geometry is not None

    @pytest.mark.asyncio
    async def test_geocode(self):
        api = DefaultMappingAPI()
        results = await api.geocode("Main Street")
        assert len(results) > 0
        assert results[0].success

    @pytest.mark.asyncio
    async def test_reverse_geocode(self):
        api = DefaultMappingAPI()
        result = await api.reverse_geocode(40.7128, -74.0060)
        assert result.success
        assert result.address is not None

    @pytest.mark.asyncio
    async def test_search_nearby(self):
        api = DefaultMappingAPI()
        results = await api.search_nearby(40.7128, -74.0060, "street", radius_km=10.0)
        assert isinstance(results, list)

    def test_get_mapping_api_default(self):
        api = get_mapping_api("default")
        assert isinstance(api, DefaultMappingAPI)

    def test_get_mapping_api_unknown_falls_back(self):
        api = get_mapping_api("unknown_provider")
        assert isinstance(api, DefaultMappingAPI)


# --- Endpoint tests ---


class TestHealthCheck:
    """Test health check endpoint."""

    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "map-service"


class TestTrackingEndpoints:
    """Test location tracking endpoints."""

    @pytest.mark.asyncio
    async def test_store_and_get_driver_location(self, client, setup_database):
        # Store location
        response = client.post(
            "/map/driver-location/driver-1/store",
            json={
                "driver_id": "driver-1",
                "latitude": 40.7128,
                "longitude": -74.0060,
                "speed_kmh": 30.0,
                "heading": 90.0,
                "trip_id": "trip-1",
            },
        )
        assert response.status_code == 200
        assert response.json()["status"] == "stored"

        # Get current location
        response = client.get("/map/driver-location/driver-1")
        assert response.status_code == 200
        data = response.json()
        assert data["driver_id"] == "driver-1"
        assert data["latitude"] == 40.7128
        assert data["longitude"] == -74.0060

    def test_get_driver_location_not_found(self, client):
        response = client.get("/map/driver-location/nonexistent")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_location_history(self, client, setup_database):
        # Store multiple locations
        for i in range(3):
            client.post(
                "/map/driver-location/driver-hist/store",
                json={
                    "driver_id": "driver-hist",
                    "latitude": 40.7128 + i * 0.001,
                    "longitude": -74.0060,
                    "trip_id": "trip-hist",
                },
            )

        response = client.get("/map/location-history/driver-hist?trip_id=trip-hist")
        assert response.status_code == 200
        data = response.json()
        assert data["driver_id"] == "driver-hist"
        assert data["total_points"] == 3

    @pytest.mark.asyncio
    async def test_location_history_empty(self, client, setup_database):
        response = client.get("/map/location-history/no-driver")
        assert response.status_code == 200
        data = response.json()
        assert data["total_points"] == 0


class TestRouteEndpoints:
    """Test route calculation and ETA endpoints."""

    @pytest.mark.asyncio
    async def test_calculate_route(self, client, setup_database):
        response = client.post(
            "/map/calculate-route",
            json={
                "origin_latitude": 40.7128,
                "origin_longitude": -74.0060,
                "dest_latitude": 40.7580,
                "dest_longitude": -73.9855,
                "trip_id": "trip-route-1",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "route_id" in data
        assert data["distance_km"] > 0
        assert data["estimated_duration_minutes"] > 0
        assert data["traffic_condition"] is not None

    @pytest.mark.asyncio
    async def test_get_route(self, client, setup_database):
        # Create a route first
        create_resp = client.post(
            "/map/calculate-route",
            json={
                "origin_latitude": 40.7128,
                "origin_longitude": -74.0060,
                "dest_latitude": 40.7580,
                "dest_longitude": -73.9855,
            },
        )
        route_id = create_resp.json()["route_id"]

        # Get it
        response = client.get(f"/map/route/{route_id}")
        assert response.status_code == 200
        assert response.json()["route_id"] == route_id

    @pytest.mark.asyncio
    async def test_get_route_not_found(self, client, setup_database):
        response = client.get("/map/route/nonexistent-id")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_create_eta(self, client, setup_database):
        # Create a route first
        route_resp = client.post(
            "/map/calculate-route",
            json={
                "origin_latitude": 40.7128,
                "origin_longitude": -74.0060,
                "dest_latitude": 40.7580,
                "dest_longitude": -73.9855,
            },
        )
        route_id = route_resp.json()["route_id"]

        # Create ETA
        response = client.post(
            "/map/eta",
            json={
                "route_id": route_id,
                "current_latitude": 40.7200,
                "current_longitude": -74.0000,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "eta_id" in data
        assert data["distance_remaining_km"] > 0
        assert data["estimated_duration_minutes"] > 0

    @pytest.mark.asyncio
    async def test_eta_for_nonexistent_route(self, client, setup_database):
        response = client.post(
            "/map/eta",
            json={
                "route_id": "nonexistent",
                "current_latitude": 40.7200,
                "current_longitude": -74.0000,
            },
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_check_deviation_no_deviation(self, client, setup_database):
        # Create a route
        route_resp = client.post(
            "/map/calculate-route",
            json={
                "origin_latitude": 40.7128,
                "origin_longitude": -74.0060,
                "dest_latitude": 40.7580,
                "dest_longitude": -73.9855,
            },
        )
        route_id = route_resp.json()["route_id"]

        # Check deviation from a point on the route
        response = client.post(
            "/map/check-deviation",
            json={
                "route_id": route_id,
                "current_latitude": 40.7128,
                "current_longitude": -74.0060,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert not data["deviation_detected"]

    @pytest.mark.asyncio
    async def test_check_deviation_with_deviation(self, client, setup_database):
        # Create a route in NY
        route_resp = client.post(
            "/map/calculate-route",
            json={
                "origin_latitude": 40.7128,
                "origin_longitude": -74.0060,
                "dest_latitude": 40.7580,
                "dest_longitude": -73.9855,
            },
        )
        route_id = route_resp.json()["route_id"]

        # Check deviation from a point far away (London)
        response = client.post(
            "/map/check-deviation",
            json={
                "route_id": route_id,
                "current_latitude": 51.5074,
                "current_longitude": -0.1278,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["deviation_detected"]
        assert data["notification_sent"]


class TestSearchEndpoints:
    """Test address search and autocomplete endpoints."""

    def test_search_address(self, client):
        response = client.get("/map/search-address?query=Main Street")
        assert response.status_code == 200
        data = response.json()
        assert data["query"] == "Main Street"
        assert len(data["results"]) > 0
        assert data["total"] > 0

    def test_search_address_with_bias(self, client):
        response = client.get(
            "/map/search-address?query=Main Street&latitude=40.7128&longitude=-74.0060"
        )
        assert response.status_code == 200
        data = response.json()
        # Should have distance_km when bias coordinates provided
        for result in data["results"]:
            assert result.get("distance_km") is not None

    def test_search_address_empty_query(self, client):
        response = client.get("/map/search-address?query=")
        assert response.status_code == 422  # Validation error

    def test_autocomplete(self, client):
        response = client.get("/map/autocomplete?query=Broadway")
        assert response.status_code == 200
        data = response.json()
        assert data["query"] == "Broadway"
        assert len(data["suggestions"]) > 0

    def test_place_pickup_pin(self, client):
        response = client.post(
            "/map/pin",
            json={
                "latitude": 40.7128,
                "longitude": -74.0060,
                "pin_type": "pickup",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["pin_type"] == "pickup"
        assert "pin_id" in data
        assert data["latitude"] == 40.7128

    def test_place_dropoff_pin(self, client):
        response = client.post(
            "/map/pin",
            json={
                "latitude": 40.7580,
                "longitude": -73.9855,
                "pin_type": "dropoff",
            },
        )
        assert response.status_code == 200
        assert response.json()["pin_type"] == "dropoff"

    def test_place_pin_invalid_type(self, client):
        response = client.post(
            "/map/pin",
            json={
                "latitude": 40.7128,
                "longitude": -74.0060,
                "pin_type": "invalid",
            },
        )
        assert response.status_code == 422

    def test_update_customer_location(self, client):
        response = client.post(
            "/map/customer-location?customer_id=cust-1&latitude=40.7128&longitude=-74.0060"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "updated"
        assert data["customer_id"] == "cust-1"

    def test_get_customer_location(self, client):
        # Update first
        client.post(
            "/map/customer-location?customer_id=cust-loc&latitude=40.7128&longitude=-74.0060"
        )
        # Get
        response = client.get("/map/customer-location/cust-loc")
        assert response.status_code == 200
        data = response.json()
        assert data["customer_id"] == "cust-loc"
        assert data["latitude"] == 40.7128

    def test_get_customer_location_not_found(self, client):
        response = client.get("/map/customer-location/nonexistent")
        assert response.status_code == 404

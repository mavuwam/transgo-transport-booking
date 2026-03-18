"""Tests for Rating System Service."""

import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.rating.main import app
from services.rating.models import Base, RatingDB, RatingAggregateDB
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


def _make_rating_payload(
    trip_id="trip-1",
    rating_type="customer_to_driver",
    rater_id="customer-1",
    ratee_id="driver-1",
    stars=5,
    feedback=None,
    trip_completed_at=None,
):
    if trip_completed_at is None:
        trip_completed_at = datetime.utcnow().isoformat()
    return {
        "trip_id": trip_id,
        "rating_type": rating_type,
        "rater_id": rater_id,
        "ratee_id": ratee_id,
        "stars": stars,
        "feedback": feedback,
        "trip_completed_at": trip_completed_at,
    }


# --- Health check ---

class TestHealthCheck:
    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy", "service": "rating"}


# --- Rating submission (12.1) ---

class TestRatingSubmission:
    @pytest.mark.asyncio
    async def test_submit_rating_success(self, client, setup_database):
        """Test successful rating submission."""
        payload = _make_rating_payload(stars=4, feedback="Great ride!")
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["stars"] == 4
        assert data["feedback"] == "Great ride!"
        assert data["trip_id"] == "trip-1"
        assert data["rater_id"] == "customer-1"
        assert data["ratee_id"] == "driver-1"

    @pytest.mark.asyncio
    async def test_submit_rating_min_stars(self, client, setup_database):
        """Test submitting minimum 1-star rating."""
        payload = _make_rating_payload(stars=1)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 201
        assert response.json()["stars"] == 1

    @pytest.mark.asyncio
    async def test_submit_rating_max_stars(self, client, setup_database):
        """Test submitting maximum 5-star rating."""
        payload = _make_rating_payload(stars=5)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 201
        assert response.json()["stars"] == 5

    @pytest.mark.asyncio
    async def test_submit_rating_invalid_stars_too_low(self, client, setup_database):
        """Test rejection of 0-star rating."""
        payload = _make_rating_payload(stars=0)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_submit_rating_invalid_stars_too_high(self, client, setup_database):
        """Test rejection of 6-star rating."""
        payload = _make_rating_payload(stars=6)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_submit_rating_expired_window(self, client, setup_database):
        """Test rejection of rating after 24-hour window."""
        old_time = (datetime.utcnow() - timedelta(hours=25)).isoformat()
        payload = _make_rating_payload(trip_completed_at=old_time)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 400
        assert "expired" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_submit_rating_within_window(self, client, setup_database):
        """Test acceptance of rating within 24-hour window."""
        recent_time = (datetime.utcnow() - timedelta(hours=23)).isoformat()
        payload = _make_rating_payload(trip_completed_at=recent_time)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 201

    @pytest.mark.asyncio
    async def test_submit_duplicate_rating(self, client, setup_database):
        """Test rejection of duplicate rating for same trip."""
        payload = _make_rating_payload()
        client.post("/ratings/submit", json=payload)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_submit_rating_self_rate(self, client, setup_database):
        """Test rejection of self-rating."""
        payload = _make_rating_payload(rater_id="user-1", ratee_id="user-1")
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 400
        assert "cannot rate themselves" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_submit_driver_to_customer_rating(self, client, setup_database):
        """Test driver rating a customer."""
        payload = _make_rating_payload(
            rating_type="driver_to_customer",
            rater_id="driver-1",
            ratee_id="customer-1",
            stars=3,
        )
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 201
        assert response.json()["rating_type"] == "driver_to_customer"

    @pytest.mark.asyncio
    async def test_submit_rating_without_feedback(self, client, setup_database):
        """Test rating submission without optional feedback."""
        payload = _make_rating_payload(feedback=None)
        response = client.post("/ratings/submit", json=payload)
        assert response.status_code == 201
        assert response.json()["feedback"] is None


# --- Rating retrieval (12.2) ---

class TestRatingRetrieval:
    @pytest.mark.asyncio
    async def test_get_user_ratings(self, client, setup_database):
        """Test getting aggregated ratings for a user."""
        # Submit a rating first
        client.post("/ratings/submit", json=_make_rating_payload(stars=4))
        response = client.get("/ratings/driver-1")
        assert response.status_code == 200
        data = response.json()
        assert data["user_id"] == "driver-1"
        assert data["total_ratings"] == 1
        assert data["average_rating"] == 4.0

    @pytest.mark.asyncio
    async def test_get_user_ratings_not_found(self, client, setup_database):
        """Test 404 for user with no ratings."""
        response = client.get("/ratings/nonexistent-user")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_rating_history(self, client, setup_database):
        """Test getting individual rating history."""
        # Submit multiple ratings for the same ratee
        for i in range(3):
            client.post(
                "/ratings/submit",
                json=_make_rating_payload(
                    trip_id=f"trip-{i}",
                    rater_id=f"customer-{i}",
                    stars=3 + i,
                ),
            )
        response = client.get("/ratings/driver-1/history")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3

    @pytest.mark.asyncio
    async def test_rating_aggregate_calculation(self, client, setup_database):
        """Test that average rating is calculated correctly."""
        stars_list = [5, 4, 3, 5, 4]
        for i, stars in enumerate(stars_list):
            client.post(
                "/ratings/submit",
                json=_make_rating_payload(
                    trip_id=f"trip-{i}",
                    rater_id=f"customer-{i}",
                    stars=stars,
                ),
            )
        response = client.get("/ratings/driver-1")
        data = response.json()
        expected_avg = round(sum(stars_list) / len(stars_list), 2)
        assert data["average_rating"] == expected_avg
        assert data["total_ratings"] == 5


# --- Aggregation job (12.2) ---

class TestAggregationJob:
    @pytest.mark.asyncio
    async def test_run_aggregation(self, client, setup_database):
        """Test the aggregation scheduled job."""
        # Submit ratings
        for i in range(3):
            client.post(
                "/ratings/submit",
                json=_make_rating_payload(
                    trip_id=f"trip-{i}",
                    rater_id=f"customer-{i}",
                    stars=4,
                ),
            )
        response = client.post("/ratings/aggregate")
        assert response.status_code == 200
        data = response.json()
        assert data["users_updated"] >= 1


# --- Quality monitoring (12.3) ---

class TestQualityMonitoring:
    @pytest.mark.asyncio
    async def test_monitoring_flags_low_rated_driver(self, client, setup_database):
        """Test that drivers below 3.5 stars over 20 trips get flagged via monitoring job."""
        # Create a driver aggregate directly with low ratings but not yet flagged
        async with async_test_session_factory() as session:
            agg = RatingAggregateDB(
                user_id="driver-low",
                user_role="driver",
                total_ratings=20,
                average_rating=2.0,
                one_star_count=0,
                two_star_count=20,
                three_star_count=0,
                four_star_count=0,
                five_star_count=0,
                is_flagged=False,
                last_updated=datetime.utcnow(),
            )
            session.add(agg)
            await session.commit()

        # Run monitoring
        response = client.post("/monitoring/run")
        assert response.status_code == 200
        data = response.json()
        assert data["newly_flagged_count"] == 1
        assert len(data["flagged_drivers"]) == 1
        assert data["flagged_drivers"][0]["user_id"] == "driver-low"

    @pytest.mark.asyncio
    async def test_monitoring_does_not_flag_above_threshold(self, client, setup_database):
        """Test that drivers above 3.5 stars are not flagged."""
        for i in range(20):
            client.post(
                "/ratings/submit",
                json=_make_rating_payload(
                    trip_id=f"trip-{i}",
                    rater_id=f"customer-{i}",
                    stars=4,
                ),
            )

        async with async_test_session_factory() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(RatingAggregateDB).where(RatingAggregateDB.user_id == "driver-1")
            )
            agg = result.scalar_one()
            agg.user_role = "driver"
            await session.commit()

        response = client.post("/monitoring/run")
        data = response.json()
        assert data["newly_flagged_count"] == 0

    @pytest.mark.asyncio
    async def test_monitoring_does_not_flag_below_min_trips(self, client, setup_database):
        """Test that drivers with fewer than 20 trips are not flagged."""
        for i in range(19):
            client.post(
                "/ratings/submit",
                json=_make_rating_payload(
                    trip_id=f"trip-{i}",
                    rater_id=f"customer-{i}",
                    stars=1,
                ),
            )

        async with async_test_session_factory() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(RatingAggregateDB).where(RatingAggregateDB.user_id == "driver-1")
            )
            agg = result.scalar_one()
            agg.user_role = "driver"
            await session.commit()

        response = client.post("/monitoring/run")
        data = response.json()
        assert data["newly_flagged_count"] == 0

    @pytest.mark.asyncio
    async def test_get_flagged_drivers(self, client, setup_database):
        """Test getting list of flagged drivers."""
        # Initially no flagged drivers
        response = client.get("/monitoring/flagged")
        assert response.status_code == 200
        assert response.json() == []

    @pytest.mark.asyncio
    async def test_monitoring_unflags_improved_driver(self, client, setup_database):
        """Test that a flagged driver gets unflagged when rating improves."""
        # Create a pre-flagged driver aggregate
        async with async_test_session_factory() as session:
            agg = RatingAggregateDB(
                user_id="driver-flagged",
                user_role="driver",
                total_ratings=20,
                average_rating=4.0,
                one_star_count=0,
                two_star_count=0,
                three_star_count=0,
                four_star_count=0,
                five_star_count=20,
                is_flagged=True,
                flagged_at=datetime.utcnow(),
                last_updated=datetime.utcnow(),
            )
            session.add(agg)
            await session.commit()

        response = client.post("/monitoring/run")
        data = response.json()
        assert data["unflagged_count"] == 1


# --- Booking flow integration (12.4) ---

class TestBookingIntegration:
    @pytest.mark.asyncio
    async def test_driver_rating_preview_with_ratings(self, client, setup_database):
        """Test getting driver rating preview for booking flow."""
        # Submit some ratings
        for i in range(3):
            client.post(
                "/ratings/submit",
                json=_make_rating_payload(
                    trip_id=f"trip-{i}",
                    rater_id=f"customer-{i}",
                    stars=5,
                ),
            )
        response = client.get("/ratings/driver-preview/driver-1")
        assert response.status_code == 200
        data = response.json()
        assert data["driver_id"] == "driver-1"
        assert data["average_rating"] == 5.0
        assert data["total_ratings"] == 3
        assert data["is_flagged"] is False

    @pytest.mark.asyncio
    async def test_driver_rating_preview_no_ratings(self, client, setup_database):
        """Test driver preview returns defaults when no ratings exist."""
        response = client.get("/ratings/driver-preview/new-driver")
        assert response.status_code == 200
        data = response.json()
        assert data["driver_id"] == "new-driver"
        assert data["average_rating"] is None
        assert data["total_ratings"] == 0
        assert data["is_flagged"] is False

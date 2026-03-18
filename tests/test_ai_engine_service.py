"""Tests for AI Engine Service."""

import pytest
from datetime import datetime
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.ai_engine.main import app
from services.ai_engine.models import Base
from shared.database.base import get_db

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

async_test_session_factory = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False,
)


async def override_get_db():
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
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def client():
    return TestClient(app)


class TestHealthCheck:
    def test_health_check(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["service"] == "ai_engine"


class TestDemandPrediction:
    async def test_predict_demand(self, client, setup_database):
        resp = client.post("/ai/predict-demand", json={
            "latitude": 40.7128, "longitude": -74.0060, "time_window_hours": 1,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "predicted_demand" in data
        assert 0 <= data["predicted_demand"] <= 1.0
        assert "confidence" in data
        assert "surge_active" in data

    async def test_predict_demand_remote_location(self, client, setup_database):
        resp = client.post("/ai/predict-demand", json={
            "latitude": 0.0, "longitude": 0.0, "time_window_hours": 2,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["predicted_demand"] <= 0.5  # Remote location = low demand

    async def test_predict_demand_invalid_coords(self, client, setup_database):
        resp = client.post("/ai/predict-demand", json={
            "latitude": 100.0, "longitude": -74.0, "time_window_hours": 1,
        })
        assert resp.status_code == 422


class TestTripDuration:
    async def test_predict_duration(self, client, setup_database):
        resp = client.post("/ai/predict-duration", json={
            "origin_lat": 40.7128, "origin_lng": -74.0060,
            "dest_lat": 40.7580, "dest_lng": -73.9855,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["predicted_minutes"] > 0
        assert data["confidence_interval_min"] < data["predicted_minutes"]
        assert data["confidence_interval_max"] > data["predicted_minutes"]
        assert data["accuracy_pct"] == 90.0

    async def test_predict_duration_with_vehicle_type(self, client, setup_database):
        resp = client.post("/ai/predict-duration", json={
            "origin_lat": 40.7128, "origin_lng": -74.0060,
            "dest_lat": 40.7580, "dest_lng": -73.9855,
            "vehicle_type": "premium",
        })
        assert resp.status_code == 200


class TestRecommendations:
    async def test_get_recommendations_new_user(self, client, setup_database):
        resp = client.get("/ai/recommendations/new-user-1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["user_id"] == "new-user-1"
        assert data["suggested_vehicle"] == "standard"
        assert data["total_trips_analyzed"] == 0

    async def test_learn_and_get_preferences(self, client, setup_database):
        client.post("/ai/learn-preferences/user-1?vehicle_type=premium&payment_method=card&destination=Airport")
        resp = client.get("/ai/recommendations/user-1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["preferred_vehicle"] == "premium"
        assert data["total_trips_analyzed"] == 1

    async def test_learn_preferences_incremental(self, client, setup_database):
        client.post("/ai/learn-preferences/user-1?vehicle_type=economy&destination=Office")
        client.post("/ai/learn-preferences/user-1?vehicle_type=premium&destination=Airport")
        resp = client.get("/ai/recommendations/user-1")
        data = resp.json()
        assert data["total_trips_analyzed"] == 2


class TestDynamicPricing:
    async def test_get_pricing(self, client, setup_database):
        resp = client.post("/ai/pricing", json={
            "latitude": 40.7128, "longitude": -74.0060,
            "vehicle_type": "standard", "distance_km": 10.0,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["base_price"] > 0
        assert data["surge_multiplier"] >= 1.0
        assert data["final_price"] > 0

    async def test_pricing_economy_cheaper(self, client, setup_database):
        economy = client.post("/ai/pricing", json={
            "latitude": 40.7128, "longitude": -74.0060,
            "vehicle_type": "economy", "distance_km": 10.0,
        }).json()
        premium = client.post("/ai/pricing", json={
            "latitude": 40.7128, "longitude": -74.0060,
            "vehicle_type": "premium", "distance_km": 10.0,
        }).json()
        assert economy["base_price"] < premium["base_price"]


class TestRouteOptimization:
    async def test_optimize_route(self, client, setup_database):
        resp = client.post("/ai/optimize-route", json={
            "origin_lat": 40.7128, "origin_lng": -74.0060,
            "dest_lat": 40.7580, "dest_lng": -73.9855,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["optimized_duration_minutes"] < data["standard_duration_minutes"]
        assert data["improvement_percentage"] > 0
        assert len(data["route_waypoints"]) >= 2


class TestFraudDetection:
    async def test_fraud_check_clean(self, client, setup_database):
        resp = client.post("/ai/fraud-check", json={
            "user_id": "user-1", "action_type": "booking", "metadata": {},
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_suspicious"] is False
        assert data["risk_score"] == 0.0

    async def test_fraud_check_suspicious_payment(self, client, setup_database):
        resp = client.post("/ai/fraud-check", json={
            "user_id": "user-1", "action_type": "payment",
            "metadata": {"amount": 1000, "failed_attempts": 3},
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_suspicious"] is True
        assert data["risk_score"] >= 0.5
        assert data["alert_id"] is not None

    async def test_fraud_check_suspicious_login(self, client, setup_database):
        resp = client.post("/ai/fraud-check", json={
            "user_id": "user-1", "action_type": "login",
            "metadata": {"new_device": True, "different_country": True},
        })
        assert resp.status_code == 200
        assert resp.json()["is_suspicious"] is True


class TestSafetyScoring:
    async def test_safety_score_new_driver(self, client, setup_database):
        resp = client.get("/ai/safety-score/new-driver")
        assert resp.status_code == 200
        data = resp.json()
        assert data["overall_score"] == 100.0
        assert data["trips_analyzed"] == 0


class TestContentMonitoring:
    async def test_clean_content(self, client, setup_database):
        resp = client.post("/ai/analyze-content?text=Hello, I am on my way&context=message")
        assert resp.status_code == 200
        assert resp.json()["is_flagged"] is False

    async def test_flagged_content(self, client, setup_database):
        resp = client.post("/ai/analyze-content?text=I will threat you with violence&context=message")
        assert resp.status_code == 200
        assert resp.json()["is_flagged"] is True


class TestRatingAnalysis:
    async def test_analyze_ratings(self, client, setup_database):
        resp = client.post("/ai/analyze-ratings/driver-1")
        assert resp.status_code == 200
        data = resp.json()
        assert "trend" in data
        assert "improvement_areas" in data


class TestEarningsSuggestions:
    async def test_get_earnings_suggestions(self, client, setup_database):
        resp = client.get("/ai/earnings-suggestions/driver-1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["driver_id"] == "driver-1"
        assert len(data["optimal_hours"]) > 0
        assert data["estimated_daily_earnings"] > 0

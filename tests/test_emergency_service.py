"""Tests for Emergency Service."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.emergency.main import app
from services.emergency.models import Base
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


def _make_emergency_payload(**overrides):
    payload = {
        "trip_id": "trip-1",
        "user_id": "customer-1",
        "driver_id": "driver-1",
        "latitude": 40.7128,
        "longitude": -74.0060,
        "emergency_type": "general",
    }
    payload.update(overrides)
    return payload


class TestHealthCheck:
    def test_health_check(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["service"] == "emergency"


class TestEmergencyActivation:
    async def test_activate_emergency(self, client, setup_database):
        resp = client.post("/emergency/activate", json=_make_emergency_payload())
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "active"
        assert data["emergency_services_notified"] is True
        assert data["safety_team_notified_at"] is not None
        assert data["dashcam_footage_flagged"] is True
        assert data["communication_logs_preserved"] is True
        assert data["trip_data_preserved"] is True
        assert data["emergency_contacts_shared"] is True

    async def test_activate_accident(self, client, setup_database):
        resp = client.post("/emergency/activate", json=_make_emergency_payload(emergency_type="accident"))
        assert resp.status_code == 201
        assert resp.json()["emergency_type"] == "accident"

    async def test_activate_medical(self, client, setup_database):
        resp = client.post("/emergency/activate", json=_make_emergency_payload(emergency_type="medical"))
        assert resp.status_code == 201

    async def test_activate_invalid_type(self, client, setup_database):
        resp = client.post("/emergency/activate", json=_make_emergency_payload(emergency_type="invalid"))
        assert resp.status_code == 400

    async def test_get_incident(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        resp = client.get(f"/emergency/{incident_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == incident_id

    async def test_get_incident_not_found(self, client, setup_database):
        resp = client.get("/emergency/nonexistent")
        assert resp.status_code == 404

    async def test_get_incidents_by_trip(self, client, setup_database):
        client.post("/emergency/activate", json=_make_emergency_payload())
        resp = client.get("/emergency/trip/trip-1")
        assert resp.status_code == 200
        assert len(resp.json()) >= 1


class TestLocationTracking:
    async def test_update_location(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        resp = client.post(f"/emergency/{incident_id}/location", json={
            "latitude": 40.7200, "longitude": -74.0100,
        })
        assert resp.status_code == 200
        assert resp.json()["latitude"] == 40.72

    async def test_update_location_resolved_incident(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        client.post(f"/emergency/{incident_id}/resolve", json={
            "resolved_by": "Officer Smith", "resolution_notes": "Situation resolved safely",
        })
        resp = client.post(f"/emergency/{incident_id}/location", json={
            "latitude": 40.72, "longitude": -74.01,
        })
        assert resp.status_code == 400


class TestEmergencyResolution:
    async def test_resolve_emergency(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        resp = client.post(f"/emergency/{incident_id}/resolve", json={
            "resolved_by": "Safety Team Lead",
            "resolution_notes": "False alarm - situation resolved without incident",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "resolved"
        assert data["resolved_at"] is not None
        assert data["resolved_by"] == "Safety Team Lead"

    async def test_resolve_already_resolved(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        client.post(f"/emergency/{incident_id}/resolve", json={
            "resolved_by": "Admin", "resolution_notes": "Resolved",
        })
        resp = client.post(f"/emergency/{incident_id}/resolve", json={
            "resolved_by": "Admin", "resolution_notes": "Resolved again",
        })
        assert resp.status_code == 400


class TestEmergencyReport:
    async def test_generate_report(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        resp = client.get(f"/emergency/{incident_id}/report")
        assert resp.status_code == 200
        data = resp.json()
        assert data["incident_id"] == incident_id
        assert len(data["actions_taken"]) > 0
        assert data["data_preserved"]["dashcam_footage"] is True

    async def test_report_with_resolution(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        client.post(f"/emergency/{incident_id}/resolve", json={
            "resolved_by": "Admin", "resolution_notes": "All clear",
        })
        resp = client.get(f"/emergency/{incident_id}/report")
        data = resp.json()
        assert data["resolved_at"] is not None
        assert data["duration_minutes"] is not None


class TestActiveEmergencies:
    async def test_get_active_emergencies(self, client, setup_database):
        client.post("/emergency/activate", json=_make_emergency_payload())
        client.post("/emergency/activate", json=_make_emergency_payload(trip_id="trip-2"))
        resp = client.get("/emergency/active/all")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    async def test_resolved_not_in_active(self, client, setup_database):
        create = client.post("/emergency/activate", json=_make_emergency_payload())
        incident_id = create.json()["id"]
        resolve_resp = client.post(f"/emergency/{incident_id}/resolve", json={
            "resolved_by": "Admin", "resolution_notes": "Done and dusted",
        })
        assert resolve_resp.status_code == 200, f"Resolve failed: {resolve_resp.json()}"
        assert resolve_resp.json()["status"] == "resolved"
        resp = client.get("/emergency/active/all")
        active = [i for i in resp.json() if i["status"] == "active"]
        assert len(active) == 0

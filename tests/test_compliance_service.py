"""Tests for Compliance Monitor Service."""

import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.compliance.main import app
from services.compliance.models import Base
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
        assert resp.json()["service"] == "compliance"


class TestDataDeletion:
    async def test_create_deletion_request(self, client, setup_database):
        resp = client.post("/compliance/delete-request", json={
            "user_id": "user-1", "reason": "gdpr",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "pending"
        assert data["user_id"] == "user-1"
        assert data["deadline_at"] is not None

    async def test_duplicate_deletion_request(self, client, setup_database):
        client.post("/compliance/delete-request", json={"user_id": "user-1"})
        resp = client.post("/compliance/delete-request", json={"user_id": "user-1"})
        assert resp.status_code == 409

    async def test_get_deletion_request(self, client, setup_database):
        create = client.post("/compliance/delete-request", json={"user_id": "user-1"})
        req_id = create.json()["id"]
        resp = client.get(f"/compliance/delete-request/{req_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == req_id

    async def test_process_deletion(self, client, setup_database):
        create = client.post("/compliance/delete-request", json={"user_id": "user-1"})
        req_id = create.json()["id"]
        resp = client.post(f"/compliance/delete-request/{req_id}/process")
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"
        assert resp.json()["completed_at"] is not None

    async def test_process_already_completed(self, client, setup_database):
        create = client.post("/compliance/delete-request", json={"user_id": "user-1"})
        req_id = create.json()["id"]
        client.post(f"/compliance/delete-request/{req_id}/process")
        resp = client.post(f"/compliance/delete-request/{req_id}/process")
        assert resp.status_code == 400


class TestAuditLog:
    async def test_create_audit_log(self, client, setup_database):
        resp = client.post(
            "/compliance/audit-log?user_id=user-1&action=view_profile&resource=user_profile&accessor_id=admin-1"
        )
        assert resp.status_code == 201
        assert resp.json()["action"] == "view_profile"

    async def test_get_audit_logs(self, client, setup_database):
        client.post("/compliance/audit-log?user_id=user-1&action=view&resource=profile&accessor_id=admin-1")
        client.post("/compliance/audit-log?user_id=user-1&action=edit&resource=profile&accessor_id=admin-1")
        resp = client.get("/compliance/audit-log/user-1")
        assert resp.status_code == 200
        assert len(resp.json()["logs"]) == 2


class TestJurisdiction:
    async def test_get_us_regulations(self, client, setup_database):
        resp = client.get("/compliance/regulations/US")
        assert resp.status_code == 200
        data = resp.json()
        assert data["jurisdiction"] == "US"
        assert data["max_driver_hours"] == 12.0
        assert data["min_customer_age"] == 18
        assert data["min_driver_age"] == 21

    async def test_get_eu_regulations(self, client, setup_database):
        resp = client.get("/compliance/regulations/EU")
        assert resp.status_code == 200
        data = resp.json()
        assert data["regulation_framework"] == "GDPR"
        assert data["requires_dashcam_consent"] is True
        assert data["max_driver_hours"] == 10.0

    async def test_get_unknown_jurisdiction(self, client, setup_database):
        resp = client.get("/compliance/regulations/XX")
        assert resp.status_code == 200
        data = resp.json()
        assert data["regulation_framework"] == "Unknown"
        assert data["requires_dashcam_consent"] is True  # Conservative default

    async def test_service_available(self, client, setup_database):
        resp = client.get("/compliance/service-available/US")
        assert resp.status_code == 200
        assert resp.json()["service_available"] is True

    async def test_service_blocked(self, client, setup_database):
        resp = client.get("/compliance/service-available/KP")
        assert resp.status_code == 200
        assert resp.json()["service_available"] is False


class TestWorkingHours:
    async def test_get_working_hours_new_driver(self, client, setup_database):
        resp = client.get("/compliance/working-hours/driver-1?jurisdiction=US")
        assert resp.status_code == 200
        data = resp.json()
        assert data["hours_worked"] == 0.0
        assert data["max_hours_allowed"] == 12.0
        assert data["is_blocked"] is False

    async def test_update_working_hours(self, client, setup_database):
        resp = client.post("/compliance/working-hours/update", json={
            "driver_id": "driver-1", "hours_to_add": 3.5, "jurisdiction": "US",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["hours_worked"] == 3.5
        assert data["hours_remaining"] == 8.5

    async def test_working_hours_accumulate(self, client, setup_database):
        client.post("/compliance/working-hours/update", json={
            "driver_id": "driver-1", "hours_to_add": 5.0, "jurisdiction": "US",
        })
        resp = client.post("/compliance/working-hours/update", json={
            "driver_id": "driver-1", "hours_to_add": 4.0, "jurisdiction": "US",
        })
        assert resp.json()["hours_worked"] == 9.0

    async def test_working_hours_block_at_limit(self, client, setup_database):
        resp = client.post("/compliance/working-hours/update", json={
            "driver_id": "driver-1", "hours_to_add": 12.0, "jurisdiction": "US",
        })
        assert resp.json()["is_blocked"] is True
        assert resp.json()["hours_remaining"] == 0.0

    async def test_eu_lower_limit(self, client, setup_database):
        resp = client.post("/compliance/working-hours/update", json={
            "driver_id": "driver-eu", "hours_to_add": 10.0, "jurisdiction": "EU",
        })
        assert resp.json()["is_blocked"] is True
        assert resp.json()["max_hours_allowed"] == 10.0


class TestInsurance:
    async def test_no_insurance_blocked(self, client, setup_database):
        resp = client.get("/compliance/insurance/driver-1")
        assert resp.status_code == 200
        assert resp.json()["is_valid"] is False
        assert resp.json()["is_blocked"] is True

    async def test_update_insurance(self, client, setup_database):
        future = (datetime.utcnow() + timedelta(days=365)).isoformat()
        resp = client.post("/compliance/insurance/update", json={
            "driver_id": "driver-1",
            "policy_number": "POL-12345",
            "provider": "SafeDrive Insurance",
            "expires_at": future,
        })
        assert resp.status_code == 200
        assert resp.json()["is_valid"] is True
        assert resp.json()["is_blocked"] is False

    async def test_check_valid_insurance(self, client, setup_database):
        future = (datetime.utcnow() + timedelta(days=365)).isoformat()
        client.post("/compliance/insurance/update", json={
            "driver_id": "driver-1",
            "policy_number": "POL-12345",
            "provider": "SafeDrive Insurance",
            "expires_at": future,
        })
        resp = client.get("/compliance/insurance/driver-1")
        assert resp.json()["is_valid"] is True
        assert resp.json()["days_until_expiry"] > 300


class TestAgeVerification:
    async def test_eligible_customer(self, client, setup_database):
        resp = client.post("/compliance/verify-age", json={
            "date_of_birth": "2000-01-01", "role": "customer",
        })
        assert resp.status_code == 200
        assert resp.json()["is_eligible"] is True
        assert resp.json()["minimum_age"] == 18

    async def test_underage_customer(self, client, setup_database):
        dob = (datetime.utcnow() - timedelta(days=365 * 16)).strftime("%Y-%m-%d")
        resp = client.post("/compliance/verify-age", json={
            "date_of_birth": dob, "role": "customer",
        })
        assert resp.json()["is_eligible"] is False

    async def test_eligible_driver(self, client, setup_database):
        resp = client.post("/compliance/verify-age", json={
            "date_of_birth": "1990-06-15", "role": "driver",
        })
        assert resp.json()["is_eligible"] is True
        assert resp.json()["minimum_age"] == 21

    async def test_underage_driver(self, client, setup_database):
        dob = (datetime.utcnow() - timedelta(days=365 * 19)).strftime("%Y-%m-%d")
        resp = client.post("/compliance/verify-age", json={
            "date_of_birth": dob, "role": "driver",
        })
        assert resp.json()["is_eligible"] is False

    async def test_invalid_date_format(self, client, setup_database):
        resp = client.post("/compliance/verify-age", json={
            "date_of_birth": "not-a-date", "role": "customer",
        })
        assert resp.status_code == 400


class TestPrivacyPolicy:
    async def test_get_default_policy(self, client, setup_database):
        resp = client.get("/compliance/privacy-policy/en")
        assert resp.status_code == 200
        data = resp.json()
        assert data["language"] == "en"
        assert data["version"] == "1.0.0"
        assert len(data["content"]) > 0


class TestRegulatoryAlerts:
    async def test_get_alerts(self, client, setup_database):
        resp = client.get("/compliance/regulatory-alerts/US")
        assert resp.status_code == 200
        assert resp.json()["jurisdiction"] == "US"

"""Tests for Lost Item Service."""

import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.lost_item.main import app
from services.lost_item.models import Base, LostItemReportDB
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


def _make_report_payload(**overrides):
    payload = {
        "trip_id": "trip-1",
        "reporter_id": "customer-1",
        "driver_id": "driver-1",
        "item_description": "Black leather wallet with credit cards",
        "item_category": "wallet",
        "contact_preference": "in_app",
    }
    payload.update(overrides)
    return payload


class TestHealthCheck:
    def test_health_check(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["service"] == "lost_item"


class TestLostItemReporting:
    async def test_report_lost_item(self, client, setup_database):
        resp = client.post("/lost-items/report", json=_make_report_payload())
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "reported"
        assert data["trip_id"] == "trip-1"
        assert data["driver_notified_at"] is not None

    async def test_report_invalid_category(self, client, setup_database):
        resp = client.post("/lost-items/report", json=_make_report_payload(item_category="spaceship"))
        assert resp.status_code == 400

    async def test_report_invalid_contact_preference(self, client, setup_database):
        resp = client.post("/lost-items/report", json=_make_report_payload(contact_preference="carrier_pigeon"))
        assert resp.status_code == 400

    async def test_get_report(self, client, setup_database):
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]
        resp = client.get(f"/lost-items/{report_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == report_id

    async def test_get_report_not_found(self, client, setup_database):
        resp = client.get("/lost-items/nonexistent")
        assert resp.status_code == 404


class TestItemFoundWorkflow:
    async def test_mark_item_found(self, client, setup_database):
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]
        resp = client.post(f"/lost-items/{report_id}/found", json={"found_by_driver": True, "notes": "Found under seat"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "found"
        assert resp.json()["found_at"] is not None

    async def test_mark_found_invalid_status(self, client, setup_database):
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]
        client.post(f"/lost-items/{report_id}/found", json={"found_by_driver": True})
        # Try to mark found again
        resp = client.post(f"/lost-items/{report_id}/found", json={"found_by_driver": True})
        assert resp.status_code == 400

    async def test_coordinate_return(self, client, setup_database):
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]
        client.post(f"/lost-items/{report_id}/found", json={"found_by_driver": True})
        resp = client.post(f"/lost-items/{report_id}/return", json={"return_method": "pickup"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "in_transit"

    async def test_confirm_return(self, client, setup_database):
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]
        client.post(f"/lost-items/{report_id}/found", json={"found_by_driver": True})
        resp = client.post(f"/lost-items/{report_id}/confirm-return")
        assert resp.status_code == 200
        assert resp.json()["status"] == "returned"
        assert resp.json()["closed_at"] is not None


class TestSearch:
    async def test_search_by_query(self, client, setup_database):
        client.post("/lost-items/report", json=_make_report_payload())
        client.post("/lost-items/report", json=_make_report_payload(
            trip_id="trip-2", item_description="Red phone case with iPhone", item_category="phone"
        ))
        resp = client.get("/lost-items/search?query=wallet")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    async def test_search_by_status(self, client, setup_database):
        client.post("/lost-items/report", json=_make_report_payload())
        resp = client.get("/lost-items/search?status=reported")
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1

    async def test_search_by_category(self, client, setup_database):
        client.post("/lost-items/report", json=_make_report_payload())
        resp = client.get("/lost-items/search?category=wallet")
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1

    async def test_search_pagination(self, client, setup_database):
        for i in range(5):
            client.post("/lost-items/report", json=_make_report_payload(trip_id=f"trip-{i}"))
        resp = client.get("/lost-items/search?page=1&page_size=2")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) == 2
        assert data["total"] == 5


class TestAutoClose:
    async def test_auto_close_old_reports(self, client, setup_database):
        # Create a report and manually age it
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]

        # Manually update created_at to 8 days ago
        async with async_test_session_factory() as session:
            from sqlalchemy import update
            await session.execute(
                update(LostItemReportDB)
                .where(LostItemReportDB.id == report_id)
                .values(created_at=datetime.utcnow() - timedelta(days=8))
            )
            await session.commit()

        resp = client.post("/lost-items/auto-close")
        assert resp.status_code == 200
        assert resp.json()["closed_count"] == 1

    async def test_auto_close_skips_recent(self, client, setup_database):
        client.post("/lost-items/report", json=_make_report_payload())
        resp = client.post("/lost-items/auto-close")
        assert resp.status_code == 200
        assert resp.json()["closed_count"] == 0


class TestFootageIntegration:
    async def test_get_footage_link(self, client, setup_database):
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]
        resp = client.get(f"/lost-items/{report_id}/footage?requester_id=customer-1")
        assert resp.status_code == 200
        assert resp.json()["footage_available"] is True

    async def test_footage_unauthorized(self, client, setup_database):
        create = client.post("/lost-items/report", json=_make_report_payload())
        report_id = create.json()["id"]
        resp = client.get(f"/lost-items/{report_id}/footage?requester_id=other-user")
        assert resp.status_code == 403

"""Tests for User Registry Service."""

import pytest
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

from services.user_registry.main import app
from services.user_registry.models import Base
from shared.database.base import get_db


# Test database URL (in-memory SQLite)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

# Create test engine
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

# Create test session factory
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


# Override the dependency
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
def sample_customer_data():
    """Sample customer registration data."""
    return {
        "first_name": "John",
        "last_name": "Doe",
        "date_of_birth": "1990-01-01",
        "email": "john.doe@example.com",
        "phone_number": "+1234567890",
        "password": "SecurePass123!",
        "government_id": {
            "document_type": "passport",
            "document_number": "AB123456",
            "issuing_country": "US",
            "expiry_date": (date.today() + timedelta(days=365)).isoformat(),
        },
        "preferred_currency": "USD",
        "emergency_contact_name": "Jane Doe",
        "emergency_contact_phone": "+1234567891",
    }


@pytest.fixture
def sample_driver_data():
    """Sample driver registration data."""
    return {
        "first_name": "Bob",
        "last_name": "Driver",
        "date_of_birth": "1985-05-15",
        "email": "bob.driver@example.com",
        "phone_number": "+1987654321",
        "password": "DriverPass456!",
        "government_id": {
            "document_type": "passport",
            "document_number": "CD789012",
            "issuing_country": "US",
            "expiry_date": (date.today() + timedelta(days=365)).isoformat(),
        },
        "drivers_license": {
            "document_type": "drivers_license",
            "document_number": "DL123456",
            "issuing_country": "US",
            "expiry_date": (date.today() + timedelta(days=365)).isoformat(),
        },
        "vehicle_registration": {
            "registration_number": "ABC123",
            "vehicle_make": "Toyota",
            "vehicle_model": "Camry",
            "vehicle_year": 2020,
            "vehicle_color": "Silver",
            "expiry_date": (date.today() + timedelta(days=365)).isoformat(),
        },
        "insurance": {
            "policy_number": "INS123456",
            "provider": "State Farm",
            "coverage_type": "Full Coverage",
            "expiry_date": (date.today() + timedelta(days=365)).isoformat(),
        },
    }


class TestHealthCheck:
    """Test health check endpoint."""

    def test_health_check(self, client):
        """Test health check returns healthy status."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy", "service": "user-registry"}


class TestCustomerRegistration:
    """Test customer registration endpoints."""

    @pytest.mark.asyncio
    async def test_register_customer_success(self, client, setup_database, sample_customer_data):
        """Test successful customer registration."""
        response = client.post("/users/register/customer", json=sample_customer_data)
        
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == sample_customer_data["email"]
        assert data["role"] == "customer"
        assert data["verification_status"] == "pending"
        assert "id" in data
        assert data["email_verified"] is False
        assert data["phone_verified"] is False

    @pytest.mark.asyncio
    async def test_register_customer_duplicate_email(self, client, setup_database, sample_customer_data):
        """Test registration fails with duplicate email."""
        # Register first customer
        client.post("/users/register/customer", json=sample_customer_data)
        
        # Try to register again with same email
        response = client.post("/users/register/customer", json=sample_customer_data)
        
        assert response.status_code == 400
        assert "email already registered" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_register_customer_underage(self, client, setup_database, sample_customer_data):
        """Test registration fails for underage customer."""
        sample_customer_data["date_of_birth"] = (date.today() - timedelta(days=365 * 17)).isoformat()
        
        response = client.post("/users/register/customer", json=sample_customer_data)
        
        assert response.status_code == 400
        assert "18 years old" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_customer_expired_id(self, client, setup_database, sample_customer_data):
        """Test registration fails with expired government ID."""
        sample_customer_data["government_id"]["expiry_date"] = (date.today() - timedelta(days=1)).isoformat()
        
        response = client.post("/users/register/customer", json=sample_customer_data)
        
        assert response.status_code == 422  # Pydantic validation error
        assert "expired" in response.json()["detail"][0]["msg"].lower()


class TestDriverRegistration:
    """Test driver registration endpoints."""

    @pytest.mark.asyncio
    async def test_register_driver_success(self, client, setup_database, sample_driver_data):
        """Test successful driver registration."""
        response = client.post("/users/register/driver", json=sample_driver_data)
        
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == sample_driver_data["email"]
        assert data["role"] == "driver"
        assert data["verification_status"] == "pending"
        assert data["total_trips"] == 0
        assert data["is_available"] is False

    @pytest.mark.asyncio
    async def test_register_driver_underage(self, client, setup_database, sample_driver_data):
        """Test registration fails for underage driver (under 21)."""
        sample_driver_data["date_of_birth"] = (date.today() - timedelta(days=365 * 20)).isoformat()
        
        response = client.post("/users/register/driver", json=sample_driver_data)
        
        assert response.status_code == 400
        assert "21 years old" in response.json()["detail"]


class TestAuthentication:
    """Test authentication endpoints."""

    @pytest.mark.asyncio
    async def test_login_success(self, client, setup_database, sample_customer_data):
        """Test successful login."""
        # Register customer first
        client.post("/users/register/customer", json=sample_customer_data)
        
        # Login
        login_data = {
            "email": sample_customer_data["email"],
            "password": sample_customer_data["password"],
        }
        response = client.post("/auth/login", json=login_data)
        
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == sample_customer_data["email"]

    @pytest.mark.asyncio
    async def test_login_invalid_credentials(self, client, setup_database, sample_customer_data):
        """Test login fails with invalid credentials."""
        # Register customer first
        client.post("/users/register/customer", json=sample_customer_data)
        
        # Try to login with wrong password
        login_data = {
            "email": sample_customer_data["email"],
            "password": "WrongPassword123!",
        }
        response = client.post("/auth/login", json=login_data)
        
        assert response.status_code == 401
        assert "invalid" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client, setup_database):
        """Test login fails for nonexistent user."""
        login_data = {
            "email": "nonexistent@example.com",
            "password": "SomePassword123!",
        }
        response = client.post("/auth/login", json=login_data)
        
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_current_user(self, client, setup_database, sample_customer_data):
        """Test getting current user profile."""
        # Register and login
        client.post("/users/register/customer", json=sample_customer_data)
        login_response = client.post("/auth/login", json={
            "email": sample_customer_data["email"],
            "password": sample_customer_data["password"],
        })
        token = login_response.json()["access_token"]
        
        # Get current user
        response = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == sample_customer_data["email"]

    @pytest.mark.asyncio
    async def test_logout(self, client, setup_database, sample_customer_data):
        """Test logout."""
        # Register and login
        client.post("/users/register/customer", json=sample_customer_data)
        login_response = client.post("/auth/login", json={
            "email": sample_customer_data["email"],
            "password": sample_customer_data["password"],
        })
        token = login_response.json()["access_token"]
        
        # Logout
        response = client.post(
            "/auth/logout",
            headers={"Authorization": f"Bearer {token}"},
        )
        
        assert response.status_code == 204


class TestProfileManagement:
    """Test profile management endpoints."""

    @pytest.mark.asyncio
    async def test_get_user_profile(self, client, setup_database, sample_customer_data):
        """Test getting user profile."""
        # Register and login
        register_response = client.post("/users/register/customer", json=sample_customer_data)
        user_id = register_response.json()["id"]
        
        login_response = client.post("/auth/login", json={
            "email": sample_customer_data["email"],
            "password": sample_customer_data["password"],
        })
        token = login_response.json()["access_token"]
        
        # Get profile
        response = client.get(
            f"/users/{user_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == user_id
        assert data["email"] == sample_customer_data["email"]

    @pytest.mark.asyncio
    async def test_update_user_profile(self, client, setup_database, sample_customer_data):
        """Test updating user profile."""
        # Register and login
        register_response = client.post("/users/register/customer", json=sample_customer_data)
        user_id = register_response.json()["id"]
        
        login_response = client.post("/auth/login", json={
            "email": sample_customer_data["email"],
            "password": sample_customer_data["password"],
        })
        token = login_response.json()["access_token"]
        
        # Update profile
        update_data = {
            "first_name": "Jane",
            "preferred_currency": "EUR",
        }
        response = client.put(
            f"/users/{user_id}",
            json=update_data,
            headers={"Authorization": f"Bearer {token}"},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["first_name"] == "Jane"
        assert data["preferred_currency"] == "EUR"

    @pytest.mark.asyncio
    async def test_unauthorized_profile_access(self, client, setup_database, sample_customer_data):
        """Test unauthorized profile access is blocked."""
        # Register two customers
        customer1_response = client.post("/users/register/customer", json=sample_customer_data)
        customer1_id = customer1_response.json()["id"]
        
        sample_customer_data["email"] = "another@example.com"
        sample_customer_data["phone_number"] = "+1999999999"
        client.post("/users/register/customer", json=sample_customer_data)
        
        # Login as customer 2
        login_response = client.post("/auth/login", json={
            "email": "another@example.com",
            "password": sample_customer_data["password"],
        })
        token = login_response.json()["access_token"]
        
        # Try to access customer 1's profile
        response = client.get(
            f"/users/{customer1_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        
        assert response.status_code == 403

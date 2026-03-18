"""Tests for API Gateway Service."""

import time
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from services.gateway.main import app
from services.gateway.rate_limiter import (
    SlidingWindowRateLimiter,
    RATE_LIMIT_TIERS,
    _get_tier_for_path,
    get_rate_limiter,
)
from services.gateway.auth_middleware import (
    TokenData,
    decode_token,
    create_refresh_token,
    refresh_access_token,
    _is_public_path,
    _check_rbac,
)
from services.gateway.service_registry import (
    ServiceInfo,
    ServiceRegistry,
    ServiceStatus,
    get_service_registry,
    PATH_SERVICE_MAP,
)
from services.gateway.event_schemas import (
    BookingEvent,
    PaymentEvent,
    TripEvent,
    RatingEvent,
    EmergencyEvent,
    DashcamEvent,
    AIEvent,
    DeadLetterQueue,
    EventTopics,
    get_dead_letter_queue,
)
from services.gateway.workflows import WorkflowOrchestrator
from shared.utils.config import get_settings


# --- Helpers ---

def _make_token(user_id: str = "user-1", role: str = "customer", expired: bool = False) -> str:
    """Create a JWT token for testing."""
    settings = get_settings()
    if expired:
        exp = datetime.utcnow() - timedelta(hours=1)
    else:
        exp = datetime.utcnow() + timedelta(hours=1)
    payload = {
        "user_id": user_id,
        "role": role,
        "exp": exp,
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Reset rate limiter between tests."""
    limiter = get_rate_limiter()
    limiter.reset()
    yield
    limiter.reset()


# ============================================================
# Health Check
# ============================================================

class TestHealthCheck:
    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "gateway"


# ============================================================
# Rate Limiter
# ============================================================

class TestRateLimiter:
    def test_tier_detection_auth(self):
        assert _get_tier_for_path("/api/auth/login") == "auth"
        assert _get_tier_for_path("/api/users/profile") == "auth"

    def test_tier_detection_booking(self):
        assert _get_tier_for_path("/api/bookings/create") == "booking"

    def test_tier_detection_payment(self):
        assert _get_tier_for_path("/api/payments/process") == "payment"

    def test_tier_detection_emergency(self):
        assert _get_tier_for_path("/api/emergency/activate") == "emergency"

    def test_tier_detection_default(self):
        assert _get_tier_for_path("/api/ratings/submit") == "default"
        assert _get_tier_for_path("/api/unknown") == "default"

    def test_sliding_window_allows_within_limit(self):
        limiter = SlidingWindowRateLimiter()
        for i in range(20):
            allowed, remaining, limit = limiter.check_rate_limit("client1", "auth")
            assert allowed is True
            assert limit == 20

    def test_sliding_window_blocks_over_limit(self):
        limiter = SlidingWindowRateLimiter()
        # Fill up the auth tier (20 requests)
        for _ in range(20):
            limiter.check_rate_limit("client1", "auth")
        # 21st request should be blocked
        allowed, remaining, limit = limiter.check_rate_limit("client1", "auth")
        assert allowed is False
        assert remaining == 0

    def test_different_clients_independent(self):
        limiter = SlidingWindowRateLimiter()
        for _ in range(20):
            limiter.check_rate_limit("client1", "auth")
        # client2 should still be allowed
        allowed, _, _ = limiter.check_rate_limit("client2", "auth")
        assert allowed is True

    def test_different_tiers_independent(self):
        limiter = SlidingWindowRateLimiter()
        for _ in range(20):
            limiter.check_rate_limit("client1", "auth")
        # Same client, different tier should still be allowed
        allowed, _, _ = limiter.check_rate_limit("client1", "booking")
        assert allowed is True

    def test_rate_limit_tiers_configured(self):
        assert RATE_LIMIT_TIERS["auth"] == (20, 60)
        assert RATE_LIMIT_TIERS["booking"] == (30, 60)
        assert RATE_LIMIT_TIERS["payment"] == (20, 60)
        assert RATE_LIMIT_TIERS["emergency"] == (50, 60)
        assert RATE_LIMIT_TIERS["default"] == (100, 60)

    def test_reset_clears_all(self):
        limiter = SlidingWindowRateLimiter()
        for _ in range(20):
            limiter.check_rate_limit("client1", "auth")
        limiter.reset()
        allowed, _, _ = limiter.check_rate_limit("client1", "auth")
        assert allowed is True

    def test_rate_limit_headers_in_response(self, client):
        token = _make_token()
        response = client.get("/health")
        assert response.status_code == 200
        assert "X-RateLimit-Limit" in response.headers
        assert "X-RateLimit-Remaining" in response.headers


# ============================================================
# Auth Middleware
# ============================================================

class TestAuthMiddleware:
    def test_public_paths_no_auth(self, client):
        response = client.get("/health")
        assert response.status_code == 200

    def test_is_public_path(self):
        assert _is_public_path("/health") is True
        assert _is_public_path("/docs") is True
        assert _is_public_path("/api/auth/login") is True
        assert _is_public_path("/api/auth/register") is True
        assert _is_public_path("/auth/refresh") is True
        assert _is_public_path("/services/health") is True
        assert _is_public_path("/api/bookings") is False

    def test_decode_valid_token(self):
        token = _make_token(user_id="u1", role="customer")
        data = decode_token(token)
        assert data.user_id == "u1"
        assert data.role == "customer"

    def test_decode_expired_token(self):
        token = _make_token(expired=True)
        with pytest.raises(Exception) as exc_info:
            decode_token(token)
        assert exc_info.value.status_code == 401

    def test_decode_invalid_token(self):
        with pytest.raises(Exception) as exc_info:
            decode_token("not-a-valid-token")
        assert exc_info.value.status_code == 401

    def test_rbac_customer_allowed(self):
        assert _check_rbac("/api/bookings/create", "customer") is True
        assert _check_rbac("/api/payments/process", "customer") is True

    def test_rbac_customer_denied(self):
        assert _check_rbac("/api/compliance/rules", "customer") is False
        assert _check_rbac("/api/ai/predict", "customer") is False

    def test_rbac_driver_allowed(self):
        assert _check_rbac("/api/bookings/accept", "driver") is True
        assert _check_rbac("/api/dashcam/activate", "driver") is True

    def test_rbac_driver_denied(self):
        assert _check_rbac("/api/compliance/rules", "driver") is False

    def test_rbac_admin_allowed_everywhere(self):
        assert _check_rbac("/api/compliance/rules", "admin") is True
        assert _check_rbac("/api/ai/predict", "admin") is True
        assert _check_rbac("/api/bookings/list", "admin") is True

    def test_rbac_unknown_path_allows_authenticated(self):
        assert _check_rbac("/api/unknown/path", "customer") is True

    def test_missing_auth_header_on_protected_route(self, client):
        response = client.get("/api/bookings")
        assert response.status_code == 401

    def test_valid_auth_header_passes(self, client):
        """Auth passes but backend service is unreachable, so we get 502."""
        token = _make_token(role="customer")
        response = client.get("/api/bookings", headers=_auth_header(token))
        # Will fail at proxy level (no backend), but auth passed
        assert response.status_code in (502, 503, 404)

    def test_rbac_denies_wrong_role(self, client):
        token = _make_token(role="customer")
        response = client.get("/api/compliance/rules", headers=_auth_header(token))
        assert response.status_code == 403

    def test_create_refresh_token(self):
        token = create_refresh_token("user-1", "customer")
        settings = get_settings()
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        assert payload["user_id"] == "user-1"
        assert payload["role"] == "customer"
        assert payload["type"] == "refresh"

    def test_refresh_access_token(self):
        refresh = create_refresh_token("user-1", "customer")
        new_access = refresh_access_token(refresh)
        settings = get_settings()
        payload = jwt.decode(new_access, settings.secret_key, algorithms=[settings.algorithm])
        assert payload["user_id"] == "user-1"
        assert payload["role"] == "customer"
        assert "type" not in payload  # access tokens don't have type

    def test_refresh_with_invalid_token(self):
        with pytest.raises(Exception) as exc_info:
            refresh_access_token("invalid-token")
        assert exc_info.value.status_code == 401

    def test_refresh_with_access_token_fails(self):
        """Using an access token as refresh should fail."""
        access = _make_token()
        with pytest.raises(Exception) as exc_info:
            refresh_access_token(access)
        assert exc_info.value.status_code == 401

    def test_token_refresh_endpoint(self, client):
        refresh = create_refresh_token("user-1", "customer")
        response = client.post(
            "/auth/refresh",
            json={"refresh_token": refresh},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    def test_token_refresh_endpoint_missing_token(self, client):
        response = client.post("/auth/refresh", json={})
        assert response.status_code == 400


# ============================================================
# Service Registry
# ============================================================

class TestServiceRegistry:
    def test_register_all_services(self):
        registry = ServiceRegistry()
        registry.register_all_services()
        services = registry.get_all_services()
        assert len(services) == 12

    def test_get_service_by_name(self):
        registry = ServiceRegistry()
        registry.register_all_services()
        svc = registry.get_service("booking")
        assert svc is not None
        assert svc.name == "booking"
        assert svc.port == 8003

    def test_get_service_not_found(self):
        registry = ServiceRegistry()
        registry.register_all_services()
        assert registry.get_service("nonexistent") is None

    def test_get_service_for_path(self):
        registry = ServiceRegistry()
        registry.register_all_services()
        svc = registry.get_service_for_path("/api/bookings/create")
        assert svc is not None
        assert svc.name == "booking"

    def test_get_service_for_unknown_path(self):
        registry = ServiceRegistry()
        registry.register_all_services()
        assert registry.get_service_for_path("/unknown") is None

    def test_all_path_mappings_resolve(self):
        registry = ServiceRegistry()
        registry.register_all_services()
        for prefix, service_name in PATH_SERVICE_MAP.items():
            svc = registry.get_service_for_path(prefix + "/test")
            assert svc is not None, f"Path {prefix} did not resolve"
            assert svc.name == service_name

    def test_service_info_to_dict(self):
        svc = ServiceInfo("test", "http://localhost:9999", 9999)
        d = svc.to_dict()
        assert d["name"] == "test"
        assert d["status"] == "unknown"
        assert d["consecutive_failures"] == 0

    def test_health_summary(self):
        registry = ServiceRegistry()
        registry.register_all_services()
        summary = registry.get_health_summary()
        assert summary["total"] == 12
        assert "services" in summary

    @pytest.mark.asyncio
    async def test_check_service_health_unhealthy(self):
        """Service health check returns unhealthy when service is down."""
        svc = ServiceInfo("test", "http://localhost:19999", 19999)
        registry = ServiceRegistry()
        status = await registry.check_service_health(svc)
        assert status == ServiceStatus.UNHEALTHY
        assert svc.consecutive_failures == 1

    def test_services_health_endpoint(self, client):
        response = client.get("/services/health")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert data["total"] == 12


# ============================================================
# Event Schemas
# ============================================================

class TestEventSchemas:
    def test_booking_event_creation(self):
        event = BookingEvent(
            event_type=EventTopics.BOOKING_CREATED,
            booking_id="b-1",
            customer_id="c-1",
        )
        assert event.event_type == "booking.created"
        assert event.booking_id == "b-1"
        assert event.event_id  # auto-generated

    def test_payment_event_creation(self):
        event = PaymentEvent(
            event_type=EventTopics.PAYMENT_INITIATED,
            payment_id="p-1",
            booking_id="b-1",
            customer_id="c-1",
            amount=25.50,
            currency="USD",
        )
        assert event.amount == 25.50
        assert event.base_currency == "USD"

    def test_trip_event_creation(self):
        event = TripEvent(
            event_type=EventTopics.TRIP_COMPLETED,
            trip_id="t-1",
            booking_id="b-1",
            driver_id="d-1",
            customer_id="c-1",
        )
        assert event.trip_id == "t-1"

    def test_rating_event_creation(self):
        event = RatingEvent(
            event_type=EventTopics.RATING_SUBMITTED,
            rating_id="r-1",
            trip_id="t-1",
            rater_id="c-1",
            ratee_id="d-1",
            stars=5,
        )
        assert event.stars == 5

    def test_emergency_event_creation(self):
        event = EmergencyEvent(
            event_type=EventTopics.EMERGENCY_ACTIVATED,
            emergency_id="e-1",
            trip_id="t-1",
            user_id="u-1",
            location={"lat": 40.7128, "lng": -74.0060},
        )
        assert event.location["lat"] == 40.7128

    def test_dashcam_event_creation(self):
        event = DashcamEvent(
            event_type=EventTopics.DASHCAM_STARTED,
            session_id="s-1",
            trip_id="t-1",
            driver_id="d-1",
        )
        assert event.session_id == "s-1"

    def test_ai_event_creation(self):
        event = AIEvent(
            event_type=EventTopics.AI_PREDICTION,
            prediction_type="demand",
            data={"zone": "downtown", "predicted_demand": 150},
            confidence=0.92,
        )
        assert event.confidence == 0.92

    def test_event_topics_defined(self):
        assert EventTopics.BOOKING_CREATED == "booking.created"
        assert EventTopics.PAYMENT_COMPLETED == "payment.completed"
        assert EventTopics.TRIP_COMPLETED == "trip.completed"
        assert EventTopics.EMERGENCY_ACTIVATED == "emergency.activated"
        assert EventTopics.DASHCAM_INCIDENT == "dashcam.incident"


# ============================================================
# Dead Letter Queue
# ============================================================

class TestDeadLetterQueue:
    def test_add_entry(self):
        dlq = DeadLetterQueue()
        entry = dlq.add("test.topic", {"key": "value"}, "test error")
        assert entry.original_topic == "test.topic"
        assert dlq.size == 1

    def test_get_all(self):
        dlq = DeadLetterQueue()
        dlq.add("t1", {}, "err1")
        dlq.add("t2", {}, "err2")
        assert len(dlq.get_all()) == 2

    def test_get_retryable(self):
        dlq = DeadLetterQueue()
        entry = dlq.add("t1", {}, "err")
        assert len(dlq.get_retryable()) == 1
        # Exhaust retries
        for _ in range(3):
            dlq.mark_retried(entry.id)
        assert len(dlq.get_retryable()) == 0

    def test_remove_entry(self):
        dlq = DeadLetterQueue()
        entry = dlq.add("t1", {}, "err")
        assert dlq.remove(entry.id) is True
        assert dlq.size == 0

    def test_remove_nonexistent(self):
        dlq = DeadLetterQueue()
        assert dlq.remove("nonexistent") is False

    def test_clear(self):
        dlq = DeadLetterQueue()
        dlq.add("t1", {}, "err1")
        dlq.add("t2", {}, "err2")
        count = dlq.clear()
        assert count == 2
        assert dlq.size == 0

    def test_dlq_endpoint(self, client):
        token = _make_token(role="admin")
        response = client.get("/dlq", headers=_auth_header(token))
        assert response.status_code == 200
        data = response.json()
        assert "size" in data
        assert "entries" in data


# ============================================================
# Proxy Routing
# ============================================================

class TestProxyRouting:
    def test_unknown_path_returns_404(self, client):
        token = _make_token(role="admin")
        response = client.get("/api/nonexistent/path", headers=_auth_header(token))
        assert response.status_code == 404

    def test_proxy_to_unreachable_service(self, client):
        """Proxy returns 502 when backend is unreachable."""
        token = _make_token(role="customer")
        response = client.get("/api/bookings/list", headers=_auth_header(token))
        assert response.status_code in (502, 503)


# ============================================================
# Workflows
# ============================================================

class TestWorkflows:
    @pytest.mark.asyncio
    async def test_booking_to_payment_failure_adds_to_dlq(self):
        """When payment service is unreachable, event goes to DLQ."""
        dlq = DeadLetterQueue()
        orchestrator = WorkflowOrchestrator()
        orchestrator._dlq = dlq
        result = await orchestrator.booking_to_payment(
            booking_id="b-1",
            customer_id="c-1",
            amount=50.0,
            currency="USD",
        )
        assert result["status"] == "failed"
        assert dlq.size == 1
        await orchestrator.close()

    @pytest.mark.asyncio
    async def test_trip_to_rating_failure_adds_to_dlq(self):
        dlq = DeadLetterQueue()
        orchestrator = WorkflowOrchestrator()
        orchestrator._dlq = dlq
        result = await orchestrator.trip_completion_to_rating(
            trip_id="t-1",
            booking_id="b-1",
            driver_id="d-1",
            customer_id="c-1",
        )
        assert result["status"] == "failed"
        assert dlq.size == 1
        await orchestrator.close()

    @pytest.mark.asyncio
    async def test_emergency_to_dashcam_failure_adds_to_dlq(self):
        dlq = DeadLetterQueue()
        orchestrator = WorkflowOrchestrator()
        orchestrator._dlq = dlq
        result = await orchestrator.emergency_to_dashcam(
            emergency_id="e-1",
            trip_id="t-1",
            user_id="u-1",
        )
        assert result["status"] == "failed"
        assert dlq.size == 1
        await orchestrator.close()

    @pytest.mark.asyncio
    async def test_ai_recommendations_degraded_on_failure(self):
        """AI workflow returns degraded status with defaults on failure."""
        orchestrator = WorkflowOrchestrator()
        result = await orchestrator.ai_to_booking_recommendations(
            customer_id="c-1",
        )
        assert result["status"] == "degraded"
        assert result["recommendations"]["vehicle_model"] == "standard"
        await orchestrator.close()

    @pytest.mark.asyncio
    async def test_booking_to_payment_success(self):
        """Successful booking→payment workflow with mocked HTTP."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"payment_id": "p-1", "status": "completed"}

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)

        orchestrator = WorkflowOrchestrator(http_client=mock_client)
        result = await orchestrator.booking_to_payment(
            booking_id="b-1",
            customer_id="c-1",
            amount=50.0,
            currency="USD",
        )
        assert result["status"] == "success"
        assert result["workflow"] == "booking_to_payment"

    @pytest.mark.asyncio
    async def test_ai_recommendations_success(self):
        """Successful AI→booking workflow with mocked HTTP."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"vehicle_model": "premium", "note": "preferred"}

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)

        orchestrator = WorkflowOrchestrator(http_client=mock_client)
        result = await orchestrator.ai_to_booking_recommendations(
            customer_id="c-1",
        )
        assert result["status"] == "success"
        assert result["recommendations"]["vehicle_model"] == "premium"


# ============================================================
# Request Logging
# ============================================================

class TestRequestLogging:
    def test_response_time_header(self, client):
        response = client.get("/health")
        assert "X-Response-Time" in response.headers

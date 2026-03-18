"""API Gateway Service - Main application.

Central entry point for all client requests. Provides:
- Rate limiting and throttling
- JWT authentication and RBAC
- Service discovery and health monitoring
- Request proxying to backend services
- Cross-service workflow orchestration
"""

import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .auth_middleware import auth_middleware, refresh_access_token
from .event_schemas import get_dead_letter_queue
from .rate_limiter import rate_limit_middleware, get_rate_limiter
from .routers import proxy
from .service_registry import get_service_registry
from .workflows import get_workflow_orchestrator

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    settings = get_settings()

    setup_logging(
        log_level="DEBUG" if settings.debug else "INFO",
        json_logs=settings.environment == "production",
    )

    # Initialize service registry
    registry = get_service_registry()
    registry.register_all_services()
    await registry.start_health_checks()

    logger.info("API Gateway started", port=8000)
    yield

    # Cleanup
    await registry.stop_health_checks()
    orchestrator = get_workflow_orchestrator()
    await orchestrator.close()
    logger.info("API Gateway shutting down")


app = FastAPI(
    title="API Gateway",
    description="Central gateway for the Transport Booking Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Middleware stack (applied in reverse order) ---

@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Log all requests and responses with timing."""
    start = time.time()
    method = request.method
    path = request.url.path

    response = await call_next(request)

    duration_ms = (time.time() - start) * 1000
    logger.info(
        "Request processed",
        method=method,
        path=path,
        status_code=response.status_code,
        duration_ms=round(duration_ms, 2),
    )
    response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
    return response


@app.middleware("http")
async def auth_middleware_handler(request: Request, call_next):
    """Authentication and RBAC middleware."""
    try:
        return await auth_middleware(request, call_next)
    except Exception as exc:
        if hasattr(exc, "status_code"):
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )
        raise


@app.middleware("http")
async def rate_limit_middleware_handler(request: Request, call_next):
    """Rate limiting middleware."""
    try:
        return await rate_limit_middleware(request, call_next)
    except Exception as exc:
        if hasattr(exc, "status_code"):
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )
        raise


# --- Static routes (before parameterized proxy routes) ---

@app.get("/health")
async def health_check():
    """Gateway health check endpoint."""
    return {"status": "healthy", "service": "gateway"}


@app.get("/services/health")
async def services_health():
    """Get health status of all backend services."""
    registry = get_service_registry()
    return registry.get_health_summary()


@app.post("/auth/refresh")
async def token_refresh(request: Request):
    """Refresh an access token using a refresh token."""
    body = await request.json()
    refresh_token = body.get("refresh_token")
    if not refresh_token:
        return JSONResponse(
            status_code=400,
            content={"detail": "refresh_token is required"},
        )
    new_token = refresh_access_token(refresh_token)
    return {"access_token": new_token, "token_type": "bearer"}


@app.get("/dlq")
async def get_dead_letters():
    """Get dead letter queue entries (admin only)."""
    dlq = get_dead_letter_queue()
    return {
        "size": dlq.size,
        "entries": [e.model_dump(mode="json") for e in dlq.get_all()],
    }


@app.post("/workflows/booking-payment")
async def workflow_booking_payment(request: Request):
    """Trigger booking → payment workflow."""
    body = await request.json()
    orchestrator = get_workflow_orchestrator()
    result = await orchestrator.booking_to_payment(
        booking_id=body["booking_id"],
        customer_id=body["customer_id"],
        amount=body["amount"],
        currency=body["currency"],
    )
    return result


@app.post("/workflows/trip-rating")
async def workflow_trip_rating(request: Request):
    """Trigger trip completion → rating workflow."""
    body = await request.json()
    orchestrator = get_workflow_orchestrator()
    result = await orchestrator.trip_completion_to_rating(
        trip_id=body["trip_id"],
        booking_id=body["booking_id"],
        driver_id=body["driver_id"],
        customer_id=body["customer_id"],
    )
    return result


@app.post("/workflows/emergency-dashcam")
async def workflow_emergency_dashcam(request: Request):
    """Trigger emergency → dashcam preservation workflow."""
    body = await request.json()
    orchestrator = get_workflow_orchestrator()
    result = await orchestrator.emergency_to_dashcam(
        emergency_id=body["emergency_id"],
        trip_id=body["trip_id"],
        user_id=body["user_id"],
        location=body.get("location"),
    )
    return result


@app.get("/workflows/ai-recommendations/{customer_id}")
async def workflow_ai_recommendations(customer_id: str):
    """Get AI recommendations for booking flow."""
    orchestrator = get_workflow_orchestrator()
    result = await orchestrator.ai_to_booking_recommendations(
        customer_id=customer_id,
    )
    return result


# --- Proxy router (parameterized, must be last) ---

app.include_router(proxy.router)


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )

"""Route proxying to backend services."""

from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, Request, Response, status

from shared.utils.logging import get_logger
from ..service_registry import ServiceRegistry, ServiceStatus, get_service_registry

logger = get_logger(__name__)

router = APIRouter()


def _strip_api_prefix(path: str, service_name: str) -> str:
    """Strip the /api/<prefix> from the path to get the backend path.

    Maps gateway paths to backend service paths:
      /api/users/... -> /users/...
      /api/auth/... -> /auth/...
      /api/bookings/... -> /bookings/...
      etc.
    """
    # Remove the /api prefix, keep the rest
    if path.startswith("/api/"):
        return "/" + "/".join(path.split("/")[2:])
    return path


async def proxy_request(
    request: Request,
    service_url: str,
    backend_path: str,
) -> Response:
    """Forward a request to a backend service.

    Args:
        request: Incoming FastAPI request.
        service_url: Backend service base URL.
        backend_path: Path on the backend service.

    Returns:
        Proxied response.
    """
    target_url = f"{service_url}{backend_path}"

    # Forward headers (excluding host)
    headers = dict(request.headers)
    headers.pop("host", None)

    body = await request.body()

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body if body else None,
                params=dict(request.query_params),
            )

        return Response(
            content=response.content,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.headers.get("content-type"),
        )
    except httpx.ConnectError:
        logger.error("Backend service unreachable", url=target_url)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Backend service is unreachable",
        )
    except httpx.TimeoutException:
        logger.error("Backend service timeout", url=target_url)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Backend service timed out",
        )


@router.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
)
async def gateway_proxy(request: Request, path: str) -> Response:
    """Proxy all /api/* requests to the appropriate backend service."""
    full_path = f"/api/{path}"
    registry = get_service_registry()
    service = registry.get_service_for_path(full_path)

    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No service found for path: {full_path}",
        )

    if service.status == ServiceStatus.UNHEALTHY and service.consecutive_failures > 3:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service '{service.name}' is currently unavailable",
        )

    backend_path = _strip_api_prefix(full_path, service.name)
    logger.info(
        "Proxying request",
        path=full_path,
        service=service.name,
        backend_path=backend_path,
    )
    return await proxy_request(request, service.url, backend_path)

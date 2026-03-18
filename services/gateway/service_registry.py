"""Service discovery with health check monitoring for all 12 services."""

import asyncio
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

import httpx

from shared.utils.config import get_settings
from shared.utils.logging import get_logger

logger = get_logger(__name__)


class ServiceStatus(str, Enum):
    """Service health status."""

    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class ServiceInfo:
    """Information about a registered service."""

    def __init__(self, name: str, url: str, port: int):
        self.name = name
        self.url = url
        self.port = port
        self.status: ServiceStatus = ServiceStatus.UNKNOWN
        self.last_check: Optional[datetime] = None
        self.consecutive_failures: int = 0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "url": self.url,
            "port": self.port,
            "status": self.status.value,
            "last_check": self.last_check.isoformat() if self.last_check else None,
            "consecutive_failures": self.consecutive_failures,
        }


# Path prefix -> service name mapping
PATH_SERVICE_MAP: Dict[str, str] = {
    "/api/users": "user_registry",
    "/api/auth": "user_registry",
    "/api/verification": "verification",
    "/api/bookings": "booking",
    "/api/payments": "payment",
    "/api/map": "map",
    "/api/trips": "trip_manager",
    "/api/ratings": "rating",
    "/api/dashcam": "dashcam",
    "/api/lost-items": "lost_item",
    "/api/ai": "ai_engine",
    "/api/emergency": "emergency",
    "/api/compliance": "compliance",
}


class ServiceRegistry:
    """Service registry with health check monitoring."""

    def __init__(self) -> None:
        self._services: Dict[str, ServiceInfo] = {}
        self._health_check_interval: int = 30  # seconds
        self._health_check_task: Optional[asyncio.Task] = None

    def register_all_services(self) -> None:
        """Register all 12 backend services from settings."""
        settings = get_settings()
        service_configs = [
            ("user_registry", settings.user_registry_url, 8001),
            ("verification", settings.verification_service_url, 8002),
            ("booking", settings.booking_service_url, 8003),
            ("payment", settings.payment_service_url, 8004),
            ("map", settings.map_service_url, 8005),
            ("trip_manager", settings.trip_manager_url, 8006),
            ("rating", settings.rating_service_url, 8007),
            ("dashcam", settings.dashcam_service_url, 8008),
            ("lost_item", settings.lost_item_service_url, 8009),
            ("ai_engine", settings.ai_engine_url, 8010),
            ("emergency", settings.emergency_service_url, 8011),
            ("compliance", settings.compliance_service_url, 8012),
        ]
        for name, url, port in service_configs:
            self._services[name] = ServiceInfo(name=name, url=url, port=port)

    def get_service(self, name: str) -> Optional[ServiceInfo]:
        """Get a registered service by name."""
        return self._services.get(name)

    def get_service_for_path(self, path: str) -> Optional[ServiceInfo]:
        """Resolve a request path to a backend service."""
        for prefix, service_name in PATH_SERVICE_MAP.items():
            if path.startswith(prefix):
                return self._services.get(service_name)
        return None

    def get_all_services(self) -> List[ServiceInfo]:
        """Get all registered services."""
        return list(self._services.values())

    async def check_service_health(self, service: ServiceInfo) -> ServiceStatus:
        """Check health of a single service.

        Args:
            service: Service to check.

        Returns:
            ServiceStatus after health check.
        """
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{service.url}/health")
                if response.status_code == 200:
                    data = response.json()
                    if data.get("status") == "healthy":
                        service.status = ServiceStatus.HEALTHY
                        service.consecutive_failures = 0
                    else:
                        service.status = ServiceStatus.UNHEALTHY
                        service.consecutive_failures += 1
                else:
                    service.status = ServiceStatus.UNHEALTHY
                    service.consecutive_failures += 1
        except Exception:
            service.status = ServiceStatus.UNHEALTHY
            service.consecutive_failures += 1

        service.last_check = datetime.utcnow()
        return service.status

    async def check_all_health(self) -> Dict[str, str]:
        """Check health of all registered services.

        Returns:
            Dict mapping service name to status.
        """
        results = {}
        tasks = []
        for service in self._services.values():
            tasks.append(self.check_service_health(service))

        statuses = await asyncio.gather(*tasks, return_exceptions=True)
        for service, svc_status in zip(self._services.values(), statuses):
            if isinstance(svc_status, Exception):
                results[service.name] = ServiceStatus.UNHEALTHY.value
            else:
                results[service.name] = svc_status.value
        return results

    async def start_health_checks(self) -> None:
        """Start periodic health check background task."""
        self._health_check_task = asyncio.create_task(self._health_check_loop())

    async def stop_health_checks(self) -> None:
        """Stop periodic health checks."""
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

    async def _health_check_loop(self) -> None:
        """Periodically check health of all services."""
        while True:
            try:
                await self.check_all_health()
            except Exception as e:
                logger.error("Health check loop error", error=str(e))
            await asyncio.sleep(self._health_check_interval)

    def get_health_summary(self) -> dict:
        """Get a summary of all service health statuses."""
        return {
            "services": {
                name: svc.to_dict() for name, svc in self._services.items()
            },
            "total": len(self._services),
            "healthy": sum(
                1
                for s in self._services.values()
                if s.status == ServiceStatus.HEALTHY
            ),
            "unhealthy": sum(
                1
                for s in self._services.values()
                if s.status == ServiceStatus.UNHEALTHY
            ),
        }


# Global registry instance
_registry: Optional[ServiceRegistry] = None


def get_service_registry() -> ServiceRegistry:
    """Get the global service registry instance."""
    global _registry
    if _registry is None:
        _registry = ServiceRegistry()
        _registry.register_all_services()
    return _registry

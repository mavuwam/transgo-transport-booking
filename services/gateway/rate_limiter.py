"""Sliding window rate limiting for API Gateway."""

import time
from collections import defaultdict
from typing import Dict, Optional, Tuple

from fastapi import HTTPException, Request, status

from shared.utils.logging import get_logger

logger = get_logger(__name__)

# Rate limit tiers: (max_requests, window_seconds)
RATE_LIMIT_TIERS: Dict[str, Tuple[int, int]] = {
    "auth": (20, 60),
    "booking": (30, 60),
    "payment": (20, 60),
    "emergency": (50, 60),
    "default": (100, 60),
}

# Path prefix to tier mapping
PATH_TIER_MAP: Dict[str, str] = {
    "/api/auth": "auth",
    "/api/users": "auth",
    "/api/bookings": "booking",
    "/api/payments": "payment",
    "/api/emergency": "emergency",
}


def _get_tier_for_path(path: str) -> str:
    """Determine rate limit tier based on request path."""
    for prefix, tier in PATH_TIER_MAP.items():
        if path.startswith(prefix):
            return tier
    return "default"


class SlidingWindowRateLimiter:
    """Sliding window rate limiter using in-memory storage."""

    def __init__(self) -> None:
        # client_key -> list of request timestamps
        self._requests: Dict[str, list] = defaultdict(list)

    def _cleanup(self, key: str, window_seconds: int) -> None:
        """Remove expired timestamps from the window."""
        cutoff = time.time() - window_seconds
        self._requests[key] = [
            ts for ts in self._requests[key] if ts > cutoff
        ]

    def check_rate_limit(
        self, client_key: str, tier: str
    ) -> Tuple[bool, int, int]:
        """Check if a request is within rate limits.

        Args:
            client_key: Unique client identifier (IP or user ID).
            tier: Rate limit tier name.

        Returns:
            Tuple of (allowed, remaining, limit).
        """
        max_requests, window = RATE_LIMIT_TIERS.get(
            tier, RATE_LIMIT_TIERS["default"]
        )
        key = f"{client_key}:{tier}"
        self._cleanup(key, window)

        current_count = len(self._requests[key])
        if current_count >= max_requests:
            return False, 0, max_requests

        self._requests[key].append(time.time())
        return True, max_requests - current_count - 1, max_requests

    def reset(self) -> None:
        """Reset all rate limit counters."""
        self._requests.clear()


# Global rate limiter instance
_rate_limiter: Optional[SlidingWindowRateLimiter] = None


def get_rate_limiter() -> SlidingWindowRateLimiter:
    """Get the global rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = SlidingWindowRateLimiter()
    return _rate_limiter


async def rate_limit_middleware(request: Request, call_next):
    """FastAPI middleware for rate limiting.

    Applies sliding window rate limiting based on client IP and path tier.
    """
    client_ip = request.client.host if request.client else "unknown"
    tier = _get_tier_for_path(request.url.path)
    limiter = get_rate_limiter()

    allowed, remaining, limit = limiter.check_rate_limit(client_ip, tier)

    if not allowed:
        logger.warning(
            "Rate limit exceeded",
            client_ip=client_ip,
            tier=tier,
            path=str(request.url.path),
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for tier '{tier}'. Try again later.",
        )

    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    response.headers["X-RateLimit-Tier"] = tier
    return response

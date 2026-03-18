"""Authentication middleware for API Gateway.

Reuses shared JWT logic from user_registry and adds RBAC.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from shared.utils.config import get_settings
from shared.utils.logging import get_logger

logger = get_logger(__name__)
security = HTTPBearer(auto_error=False)

# Public paths that don't require authentication
PUBLIC_PATHS: Set[str] = {
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/register/customer",
    "/api/auth/register/driver",
    "/auth/refresh",
    "/services/health",
}

# Role-based access control: path prefix -> allowed roles
RBAC_RULES: Dict[str, List[str]] = {
    "/api/bookings": ["customer", "driver", "admin"],
    "/api/payments": ["customer", "admin"],
    "/api/ratings": ["customer", "driver", "admin"],
    "/api/trips": ["customer", "driver", "admin"],
    "/api/dashcam": ["driver", "admin"],
    "/api/lost-items": ["customer", "driver", "admin"],
    "/api/emergency": ["customer", "driver", "admin"],
    "/api/compliance": ["admin"],
    "/api/ai": ["admin"],
    "/api/verification": ["driver", "admin"],
    "/api/users": ["customer", "driver", "admin"],
    "/api/map": ["customer", "driver", "admin"],
}


class TokenData:
    """Decoded token data."""

    def __init__(self, user_id: str, role: str, exp: datetime):
        self.user_id = user_id
        self.role = role
        self.exp = exp


def decode_token(token: str) -> TokenData:
    """Decode and validate a JWT token.

    Args:
        token: JWT token string.

    Returns:
        TokenData with user info.

    Raises:
        HTTPException: If token is invalid or expired.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.algorithm]
        )
        user_id: Optional[str] = payload.get("user_id")
        role: Optional[str] = payload.get("role")
        exp_ts = payload.get("exp")

        if user_id is None or role is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
            )
        exp = datetime.fromtimestamp(exp_ts) if exp_ts else datetime.utcnow()
        return TokenData(user_id=user_id, role=role, exp=exp)

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        )
    except (jwt.JWTClaimsError, JWTError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )


def create_refresh_token(user_id: str, role: str) -> str:
    """Create a refresh token with longer expiry.

    Args:
        user_id: User ID.
        role: User role.

    Returns:
        Encoded JWT refresh token.
    """
    settings = get_settings()
    expire = datetime.utcnow() + timedelta(days=7)
    payload = {
        "user_id": user_id,
        "role": role,
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "refresh",
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def refresh_access_token(refresh_token: str) -> str:
    """Generate a new access token from a refresh token.

    Args:
        refresh_token: Valid refresh token.

    Returns:
        New access token.

    Raises:
        HTTPException: If refresh token is invalid.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            refresh_token, settings.secret_key, algorithms=[settings.algorithm]
        )
        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
        user_id = payload.get("user_id")
        role = payload.get("role")
        if not user_id or not role:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token payload",
            )

        expire = datetime.utcnow() + timedelta(
            minutes=settings.access_token_expire_minutes
        )
        new_payload = {
            "user_id": user_id,
            "role": role,
            "exp": expire,
            "iat": datetime.utcnow(),
        }
        return jwt.encode(
            new_payload, settings.secret_key, algorithm=settings.algorithm
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired",
        )
    except (jwt.JWTClaimsError, JWTError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )


def _is_public_path(path: str) -> bool:
    """Check if a path is public (no auth required)."""
    return path in PUBLIC_PATHS or path.startswith("/docs") or path.startswith("/redoc")


def _check_rbac(path: str, role: str) -> bool:
    """Check if a role is allowed to access a path.

    Args:
        path: Request path.
        role: User role.

    Returns:
        True if access is allowed.
    """
    for prefix, allowed_roles in RBAC_RULES.items():
        if path.startswith(prefix):
            return role in allowed_roles
    # Default: allow authenticated users
    return True


async def auth_middleware(request: Request, call_next):
    """FastAPI middleware for JWT authentication and RBAC.

    Validates JWT tokens and enforces role-based access control.
    """
    path = request.url.path

    if _is_public_path(path):
        return await call_next(request)

    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )

    token = auth_header.split(" ", 1)[1]
    token_data = decode_token(token)

    if not _check_rbac(path, token_data.role):
        logger.warning(
            "RBAC denied",
            user_id=token_data.user_id,
            role=token_data.role,
            path=path,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{token_data.role}' not authorized for this resource",
        )

    # Attach user info to request state
    request.state.user_id = token_data.user_id
    request.state.user_role = token_data.role

    response = await call_next(request)
    return response

"""Custom error classes for the application."""

from typing import Any, Dict, Optional


class AppError(Exception):
    """Base application error."""

    def __init__(
        self,
        message: str,
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class ValidationError(AppError):
    """Validation error."""

    def __init__(
        self, message: str = "Validation failed", details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message, status_code=400, details=details)


class AuthenticationError(AppError):
    """Authentication error."""

    def __init__(
        self, message: str = "Authentication failed", details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message, status_code=401, details=details)


class AuthorizationError(AppError):
    """Authorization error."""

    def __init__(
        self, message: str = "Access denied", details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message, status_code=403, details=details)


class NotFoundError(AppError):
    """Resource not found error."""

    def __init__(
        self, message: str = "Resource not found", details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message, status_code=404, details=details)


class ConflictError(AppError):
    """Resource conflict error."""

    def __init__(
        self, message: str = "Resource conflict", details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message, status_code=409, details=details)


class ServiceUnavailableError(AppError):
    """Service unavailable error."""

    def __init__(
        self, message: str = "Service unavailable", details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message, status_code=503, details=details)

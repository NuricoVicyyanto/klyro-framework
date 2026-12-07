from __future__ import annotations

from klyro import ApplicationError, HTTPException

__all__ = [
    "ApiError",
    "InvalidCursorError",
    "OpenAPIError",
    "PaginationError",
    "ResourceError",
    "SensitiveFieldError",
]


class ApiError(ApplicationError):
    """Base class for API resource, pagination, and documentation errors."""


class ResourceError(ApiError):
    """Raised for invalid resource declarations or serialization."""


class SensitiveFieldError(ResourceError):
    """Raised when a resource attempts to expose a sensitive field."""


class PaginationError(ApiError):
    """Raised for invalid pagination parameters or configuration."""


class InvalidCursorError(HTTPException):
    """A 400 response for invalid or tampered pagination cursors."""

    def __init__(self, detail: str = "Invalid cursor") -> None:
        super().__init__(400, detail)


class OpenAPIError(ApiError):
    """Raised when OpenAPI document generation fails."""

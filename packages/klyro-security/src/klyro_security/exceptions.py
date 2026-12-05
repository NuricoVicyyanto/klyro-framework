from __future__ import annotations

from klyro import ApplicationError, HTTPException

__all__ = [
    "AuthenticationError",
    "AuthenticationRequired",
    "AuthorizationDenied",
    "CsrfError",
    "InvalidCredentials",
    "PasswordResetError",
    "PolicyError",
    "RateLimitExceeded",
    "SecurityError",
    "SessionError",
    "TokenError",
]


class SecurityError(ApplicationError):
    """Base class for security configuration and domain failures."""


class AuthenticationError(HTTPException):
    """A 401 response for failed or missing authentication."""

    def __init__(
        self,
        detail: str = "Unauthenticated",
        *,
        scheme: str = "Bearer",
    ) -> None:
        super().__init__(401, detail, headers={"WWW-Authenticate": scheme})


class AuthenticationRequired(AuthenticationError):
    """A 401 response when a route requires an authenticated principal."""

    def __init__(self, detail: str = "Authentication required") -> None:
        super().__init__(detail)


class InvalidCredentials(AuthenticationError):
    """A 401 response for invalid login credentials."""

    def __init__(self, detail: str = "Invalid credentials") -> None:
        super().__init__(detail)


class AuthorizationDenied(HTTPException):
    """A 403 response for a denied authorization check."""

    def __init__(self, detail: str = "Forbidden") -> None:
        super().__init__(403, detail)


class CsrfError(HTTPException):
    """A 403 response for a missing or invalid CSRF token."""

    def __init__(self, detail: str = "Invalid CSRF token") -> None:
        super().__init__(403, detail)


class RateLimitExceeded(HTTPException):
    """A 429 response when a rate limit is exceeded."""

    def __init__(self, retry_after: int = 60, detail: str = "Too Many Requests") -> None:
        self.retry_after = max(1, int(retry_after))
        super().__init__(
            429,
            detail,
            headers={"Retry-After": str(self.retry_after)},
        )


class SessionError(SecurityError):
    """Raised for invalid session configuration or lifecycle operations."""


class TokenError(SecurityError):
    """Raised for invalid API token configuration or operations."""


class PasswordResetError(SecurityError):
    """Raised when a password reset token is invalid or already used."""


class PolicyError(SecurityError):
    """Raised for invalid policy or gate registration."""

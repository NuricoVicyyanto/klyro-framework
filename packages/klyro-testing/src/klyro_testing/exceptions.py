from __future__ import annotations

from klyro import ApplicationError

__all__ = [
    "DatabaseSafetyError",
    "DebugError",
    "FactoryConfigurationError",
    "ProfilingError",
    "TestClientError",
    "TestingError",
]


class TestingError(ApplicationError):
    """Base class for Klyro testing utility failures."""


class TestClientError(TestingError):
    """Raised for invalid in-process test client usage."""

    __test__ = False


class DatabaseSafetyError(TestingError):
    """Raised when a destructive database operation targets a non-test database."""


class FactoryConfigurationError(TestingError):
    """Raised for invalid factory declarations."""


class DebugError(TestingError):
    """Raised for invalid diagnostic inspection."""


class ProfilingError(TestingError):
    """Raised for invalid profiling configuration."""

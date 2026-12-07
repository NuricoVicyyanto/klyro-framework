from __future__ import annotations

from klyro import ApplicationError

__all__ = ["ViteConfigurationError", "ViteError"]


class ViteError(ApplicationError):
    """Raised when Vite assets or manifests cannot be resolved."""


class ViteConfigurationError(ViteError):
    """Raised for invalid Vite configuration."""

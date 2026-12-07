from __future__ import annotations

from klyro import ApplicationError

__all__ = [
    "AssetError",
    "FormValidationError",
    "TemplateNotFoundError",
    "TemplateRenderError",
    "ViewConfigurationError",
    "ViewError",
]


class ViewError(ApplicationError):
    """Base class for view, asset, and form failures."""


class ViewConfigurationError(ViewError):
    """Raised for invalid view or asset configuration."""


class TemplateNotFoundError(ViewError):
    """Raised when a requested template does not exist."""


class TemplateRenderError(ViewError):
    """Raised when Jinja2 cannot render a template."""


class AssetError(ViewError):
    """Raised for invalid or missing asset paths and manifests."""


class FormValidationError(ViewError):
    """Raised when a form fails Pydantic validation."""

    def __init__(self, form: object) -> None:
        self.form = form
        super().__init__("Form validation failed")

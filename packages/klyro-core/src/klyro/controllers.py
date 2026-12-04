from __future__ import annotations

from collections.abc import Iterable, Mapping
from http import HTTPStatus
from typing import Any

from klyro.http import Headers, JSONResponse, RedirectResponse, Response, TextResponse

__all__ = ["CONVENTIONAL_ACTIONS", "Controller"]

HeaderSource = Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None

CONVENTIONAL_ACTIONS: Mapping[str, tuple[tuple[str, str], ...]] = {
    "index": (("GET", ""),),
    "show": (("GET", "/{id}"),),
    "store": (("POST", ""),),
    "update": (("PUT", "/{id}"), ("PATCH", "/{id}")),
    "destroy": (("DELETE", "/{id}"),),
}


class Controller:
    """Base class for application controllers.

    Controllers are resolved through the application dependency container and
    receive request action parameters through the same injection engine used by
    route handlers. ``Request`` is injected into action methods by annotation.
    """

    def json(
        self,
        content: Any,
        *,
        status_code: int | HTTPStatus = 200,
        headers: HeaderSource = None,
    ) -> JSONResponse:
        """Return a JSON response."""
        return JSONResponse(content, status_code=status_code, headers=headers)

    def text(
        self,
        content: str | bytes = "",
        *,
        status_code: int | HTTPStatus = 200,
        headers: HeaderSource = None,
    ) -> TextResponse:
        """Return a plain text response."""
        return TextResponse(content, status_code=status_code, headers=headers)

    def no_content(self, *, headers: HeaderSource = None) -> Response:
        """Return an empty 204 response."""
        return Response(status_code=204, headers=headers)

    def redirect(
        self,
        location: str,
        *,
        status_code: int | HTTPStatus = 302,
        headers: HeaderSource = None,
    ) -> RedirectResponse:
        """Return a redirect response."""
        return RedirectResponse(location, status_code=status_code, headers=headers)

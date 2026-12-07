from __future__ import annotations

from http import HTTPStatus
from typing import Any

from klyro import HTTPException, JSONResponse, Request, Response
from klyro_view.exceptions import TemplateNotFoundError
from klyro_view.responses import HTMLResponse
from klyro_view.view import ViewEngine

__all__ = ["ErrorPages"]


class ErrorPages:
    """Render customizable HTML error pages while keeping API errors as JSON."""

    def __init__(self, engine: ViewEngine, *, debug: bool = False) -> None:
        self.engine = engine
        self.debug = debug

    async def handle_http(self, request: Request, exc: Exception) -> Response:
        if not isinstance(exc, HTTPException):
            return await self.handle_exception(request, exc)
        return self.render(request, exc.status_code, exc.detail, headers=exc.headers)

    async def handle_exception(self, request: Request, exc: Exception) -> Response:
        detail = f"{type(exc).__name__}: {exc}" if self.debug else "Internal Server Error"
        return self.render(request, 500, detail)

    def render(
        self,
        request: Request,
        status_code: int,
        detail: Any = None,
        *,
        headers: dict[str, str] | None = None,
    ) -> Response:
        if not self._wants_html(request):
            return JSONResponse(
                {"detail": detail or self._title(status_code)},
                status_code=status_code,
                headers=headers,
            )
        context = {
            "status": status_code,
            "title": self._title(status_code),
            "detail": detail if self.debug or status_code < 500 else None,
            "request_id": request.state.get("request_id"),
        }
        try:
            return self.engine.render(
                f"errors/{status_code}.html",
                context,
                request=request,
                status_code=status_code,
                headers=headers,
            )
        except TemplateNotFoundError:
            try:
                return self.engine.render(
                    "errors/error.html",
                    context,
                    request=request,
                    status_code=status_code,
                    headers=headers,
                )
            except TemplateNotFoundError:
                return HTMLResponse(
                    f"<!doctype html><title>{context['title']}</title>"
                    f"<h1>{status_code} {context['title']}</h1>",
                    status_code=status_code,
                    headers=headers,
                )

    @staticmethod
    def _wants_html(request: Request) -> bool:
        accept = request.headers.get("accept", "").lower()
        return "text/html" in accept and "application/json" not in accept

    @staticmethod
    def _title(status_code: int) -> str:
        try:
            return HTTPStatus(status_code).phrase
        except ValueError:
            return "Error"

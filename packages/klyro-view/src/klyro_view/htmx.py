from __future__ import annotations

import json
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from klyro import NextHandler, Request, Response
from klyro_view.exceptions import ViewError
from klyro_view.view import ViewEngine

if TYPE_CHECKING:
    from klyro_view.forms import Form

__all__ = ["Htmx", "HtmxConfig", "HtmxMiddleware"]


class HtmxConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    enabled: bool = True
    request_header: str = "hx-request"
    request_value: str = "true"
    redirect_header: str = "hx-redirect"
    location_header: str = "hx-location"
    refresh_header: str = "hx-refresh"
    trigger_header: str = "hx-trigger"
    push_url_header: str = "hx-push-url"
    replace_url_header: str = "hx-replace-url"
    retarget_header: str = "hx-retarget"
    reswap_header: str = "hx-reswap"
    reselect_header: str = "hx-reselect"

    @field_validator("enabled", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off", ""}:
                return False
        return value

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> HtmxConfig:
        try:
            return cls.model_validate(dict(values))
        except ValidationError as exc:
            raise ViewError(f"Invalid HTMX configuration: {exc}") from exc


def is_htmx(request: Request, config: HtmxConfig | None = None) -> bool:
    settings = config or HtmxConfig()
    return (
        settings.enabled
        and request.headers.get(settings.request_header, "").strip().lower()
        == settings.request_value.lower()
    )


class Htmx:
    """Server-side helpers for HTMX requests and response headers."""

    def __init__(self, config: HtmxConfig | None = None) -> None:
        self.config = config or HtmxConfig()

    def is_request(self, request: Request) -> bool:
        return is_htmx(request, self.config)

    def redirect(self, response: Response, url: str, *, permanent: bool = False) -> Response:
        response.headers.set(self.config.redirect_header, url)
        if permanent:
            response.headers.set("HX-Refresh", "true")
        return response

    def location(
        self, response: Response, url: str, *, context: Mapping[str, Any] | None = None
    ) -> Response:
        payload: Any = url if not context else {"path": url, **dict(context)}
        response.headers.set(
            self.config.location_header,
            json.dumps(payload, separators=(",", ":")),
        )
        return response

    def refresh(self, response: Response) -> Response:
        response.headers.set(self.config.refresh_header, "true")
        return response

    def trigger(
        self,
        response: Response,
        event: str,
        *,
        detail: Mapping[str, Any] | None = None,
    ) -> Response:
        value: Any = event if detail is None else {event: dict(detail)}
        response.headers.set(
            self.config.trigger_header,
            json.dumps(value, separators=(",", ":")),
        )
        return response

    def push_url(self, response: Response, url: str) -> Response:
        response.headers.set(self.config.push_url_header, url)
        return response

    def replace_url(self, response: Response, url: str) -> Response:
        response.headers.set(self.config.replace_url_header, url)
        return response

    def retarget(self, response: Response, selector: str) -> Response:
        response.headers.set(self.config.retarget_header, selector)
        return response

    def reswap(self, response: Response, strategy: str) -> Response:
        response.headers.set(self.config.reswap_header, strategy)
        return response

    def reselect(self, response: Response, selector: str) -> Response:
        response.headers.set(self.config.reselect_header, selector)
        return response

    def render(
        self,
        request: Request,
        engine: ViewEngine,
        *,
        template: str,
        partial: str | None = None,
        context: Mapping[str, Any] | None = None,
        status_code: int = 200,
    ) -> Response:
        selected = partial if partial and self.is_request(request) else template
        return engine.render(
            selected,
            context,
            request=request,
            status_code=status_code,
        )

    def validation_errors(
        self,
        request: Request,
        engine: ViewEngine,
        form: Form[Any],
        *,
        template: str,
        partial: str | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> Response:
        values = dict(context or {})
        values["form"] = form
        return self.render(
            request,
            engine,
            template=template,
            partial=partial,
            context=values,
            status_code=422,
        )


class HtmxMiddleware:
    """Bind HTMX detection to request state without coupling core HTTP."""

    def __init__(self, config: HtmxConfig | None = None) -> None:
        self.config = config or HtmxConfig()

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        request.state["htmx"] = is_htmx(request, self.config)
        return await call_next(request)

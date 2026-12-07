from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jinja2 import (
    ChoiceLoader,
    Environment,
    FileSystemBytecodeCache,
    FileSystemLoader,
    PackageLoader,
    StrictUndefined,
    TemplateNotFound,
    Undefined,
    select_autoescape,
)

from klyro import Application, Request
from klyro_view.config import ViewConfig
from klyro_view.exceptions import TemplateNotFoundError, TemplateRenderError, ViewError
from klyro_view.responses import HTMLResponse

if TYPE_CHECKING:
    from klyro_view.assets import AssetManager

__all__ = ["View", "ViewEngine"]

ContextProcessor = Callable[[Request | None], Mapping[str, Any]]


class ViewEngine:
    """Jinja2-backed template engine with a stable Klyro-facing API."""

    def __init__(
        self,
        config: ViewConfig | None = None,
        *,
        assets: AssetManager | None = None,
    ) -> None:
        self.config = config or ViewConfig()
        self.base_path = Path(self.config.base_path).expanduser().resolve()
        self.assets = assets
        self._context_processors: list[ContextProcessor] = []
        template_dirs = [
            (self.base_path / directory).resolve() for directory in self.config.template_dirs
        ]
        loaders: list[Any] = [FileSystemLoader([str(path) for path in template_dirs])]
        loaders.append(PackageLoader("klyro_view", "templates"))
        bytecode_cache = None
        if self.config.cache_templates:
            cache_dir = (self.base_path / self.config.cache_dir).resolve()
            cache_dir.mkdir(parents=True, exist_ok=True)
            bytecode_cache = FileSystemBytecodeCache(str(cache_dir), "%s.cache")
        self.environment = Environment(
            loader=ChoiceLoader(loaders),
            autoescape=select_autoescape(
                enabled_extensions=("html", "htm", "xml", "svg"),
                default_for_string=True,
            ),
            auto_reload=self.config.auto_reload,
            cache_size=400 if self.config.cache_templates else 0,
            undefined=StrictUndefined if self.config.strict_undefined else Undefined,
            bytecode_cache=bytecode_cache,
            extensions=list(self.config.extensions),
        )
        self._install_helpers()

    @property
    def template_dirs(self) -> tuple[Path, ...]:
        return tuple(
            (self.base_path / directory).resolve() for directory in self.config.template_dirs
        )

    def add_filter(self, name: str, function: Callable[..., Any]) -> None:
        self.environment.filters[name] = function

    def add_global(self, name: str, value: Any) -> None:
        self.environment.globals[name] = value

    def add_extension(self, extension: str) -> None:
        self.environment.add_extension(extension)

    def add_context_processor(self, processor: ContextProcessor) -> None:
        self._context_processors.append(processor)

    def render(
        self,
        template_name: str,
        context: Mapping[str, Any] | None = None,
        *,
        request: Request | None = None,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
    ) -> HTMLResponse:
        try:
            template = self.environment.get_template(template_name)
        except TemplateNotFound as exc:
            raise TemplateNotFoundError(f"Template not found: {template_name!r}") from exc
        values: dict[str, Any] = {"request": request}
        if self.config.default_layout is not None:
            values["layout"] = self.config.default_layout
        values.update(context or {})
        for processor in self._context_processors:
            values.update(processor(request))
        values["url"] = self._url_helper(request)
        values["asset"] = self._asset_helper()
        values["csrf_token"] = self._csrf_helper(request)
        values["old"] = self._old_helper(request)
        values["errors"] = self._errors_helper(request)
        values["flash"] = self._flash_helper(request)
        values["current_route"] = None if request is None else request.state.get("route_name")
        values["route_is"] = self._route_is_helper(request)
        try:
            rendered = template.render(**values)
        except Exception as exc:
            raise TemplateRenderError(
                f"Could not render template {template_name!r}: {type(exc).__name__}"
            ) from exc
        return HTMLResponse(rendered, status_code=status_code, headers=headers)

    def render_string(
        self,
        source: str,
        context: Mapping[str, Any] | None = None,
        *,
        request: Request | None = None,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
    ) -> HTMLResponse:
        try:
            template = self.environment.from_string(source)
            rendered = template.render(**(dict(context or {}) | {"request": request}))
        except Exception as exc:
            raise TemplateRenderError(
                f"Could not render template string: {type(exc).__name__}"
            ) from exc
        return HTMLResponse(rendered, status_code=status_code, headers=headers)

    def clear_cache(self) -> None:
        if self.environment.cache is not None:
            self.environment.cache.clear()
        cache_dir = (self.base_path / self.config.cache_dir).resolve()
        if cache_dir.exists():
            shutil.rmtree(cache_dir)

    def _install_helpers(self) -> None:
        self.environment.globals.update(
            {
                "url": self._url_helper(None),
                "asset": self._asset_helper(),
                "csrf_token": self._csrf_helper(None),
                "old": self._old_helper(None),
                "errors": self._errors_helper(None),
                "flash": self._flash_helper(None),
                "current_route": None,
                "route_is": self._route_is_helper(None),
            }
        )

    def _url_helper(self, request: Request | None) -> Callable[..., str]:
        def url(route_name: str, **params: str | int) -> str:
            app = None if request is None else request.state.get("app")
            if not isinstance(app, Application):
                raise ViewError("URL generation requires an application request context")
            return app.url_for(route_name, **params)

        return url

    def _asset_helper(self) -> Callable[[str], str]:
        def asset(path: str) -> str:
            if self.assets is None:
                raise ViewError("Asset manager is not configured")
            return self.assets.url(path)

        return asset

    def _csrf_helper(self, request: Request | None) -> Callable[[], str]:
        def token() -> str:
            if request is None:
                return ""
            try:
                from klyro_security import csrf_token
            except ImportError:
                return ""
            try:
                return str(csrf_token(request))
            except Exception:
                return ""

        return token

    @staticmethod
    def _old_helper(request: Request | None) -> Callable[[str, Any], Any]:
        def old(name: str, default: Any = "") -> Any:
            if request is None:
                return default
            session = request.state.get("session")
            if session is None:
                return default
            values = session.get("_old_input", {})
            return values.get(name, default) if isinstance(values, dict) else default

        return old

    @staticmethod
    def _errors_helper(request: Request | None) -> Callable[[str], Any]:
        def errors(name: str | None = None) -> Any:
            if request is None:
                return {} if name is None else None
            session = request.state.get("session")
            values = {} if session is None else session.get("_form_errors", {})
            if not isinstance(values, dict):
                return {} if name is None else None
            return values if name is None else values.get(name)

        return errors

    @staticmethod
    def _flash_helper(request: Request | None) -> Callable[[str | None], Any]:
        def flash(level: str | None = None) -> Any:
            if request is None:
                return []
            from klyro_view.forms import Flash

            if "_flash_messages" not in request.state:
                request.state["_flash_messages"] = Flash.consume(request)
            values = request.state.get("_flash_messages", [])
            if not isinstance(values, list):
                return []
            if level is None:
                return values
            return [item for item in values if item.get("level") == level]

        return flash

    @staticmethod
    def _route_is_helper(request: Request | None) -> Callable[[str], bool]:
        def route_is(name: str) -> bool:
            return request is not None and request.state.get("route_name") == name

        return route_is


_default_engine: ViewEngine | None = None
_request_engine: ContextVar[ViewEngine | None] = ContextVar("klyro_view_engine", default=None)


class View:
    """Convenience facade for the configured default view engine."""

    @classmethod
    def configure(cls, engine: ViewEngine | None) -> None:
        global _default_engine
        _default_engine = engine

    @classmethod
    def engine(cls) -> ViewEngine:
        engine = _request_engine.get() or _default_engine
        if engine is None:
            raise ViewError("View engine is not configured")
        return engine

    @classmethod
    def render(
        cls,
        template_name: str,
        context: Mapping[str, Any] | None = None,
        *,
        request: Request | None = None,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
    ) -> HTMLResponse:
        return cls.engine().render(
            template_name,
            context,
            request=request,
            status_code=status_code,
            headers=headers,
        )

    @classmethod
    @contextmanager
    def use(cls, engine: ViewEngine) -> Iterator[None]:
        token = _request_engine.set(engine)
        try:
            yield
        finally:
            _request_engine.reset(token)

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping
from contextlib import asynccontextmanager
from typing import Any, TypeAlias, cast, overload

from klyro.asgi import Message, Receive, Scope, Send
from klyro.config import Config
from klyro.container import Container, Lifetime
from klyro.controllers import CONVENTIONAL_ACTIONS, Controller
from klyro.environment import Environment
from klyro.exceptions import (
    ContainerError,
    ControllerError,
    HandlerError,
    HTTPException,
    LifecycleError,
    ProviderError,
    ProviderRegistrationError,
)
from klyro.http import JSONResponse, Request, Response, StreamingResponse, TextResponse
from klyro.middleware import MiddlewareCallable, MiddlewareLike
from klyro.providers import ServiceProvider, order_providers
from klyro.routing import Handler, Route, Router

__all__ = ["Application", "ExceptionHandler", "ResponseValue"]

logger = logging.getLogger("klyro")

ResponseValue: TypeAlias = (
    Response | Mapping[str, Any] | list[Any] | str | int | float | bool | None
)
ExceptionHandler: TypeAlias = Callable[
    [Request, Exception], ResponseValue | Awaitable[ResponseValue]
]
LifecycleHook: TypeAlias = Callable[[], Any]
RouteDecorator: TypeAlias = Callable[[Handler], Handler]


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    parsed = int(value)
    if parsed < 1:
        raise ValueError("Request limits must be positive")
    return parsed


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    parsed = float(value)
    if parsed <= 0:
        raise ValueError("Request limits must be positive")
    return parsed


def _is_request_type(annotation: Any) -> bool:
    return inspect.isclass(annotation) and issubclass(annotation, Request)


def _is_async_callable(callback: Callable[..., Any]) -> bool:
    if inspect.iscoroutinefunction(callback):
        return True
    return inspect.iscoroutinefunction(type(callback).__call__)


class Application:
    """An independent ASGI application.

    Each instance owns its configuration, router, container, middleware, and
    lifecycle hooks. No module-level mutable state is shared between instances.

    Args:
        config: Nested configuration mapping or an existing :class:`Config`.
        container: Optional pre-populated container. When omitted, a new
            container is created.
        debug: Explicit debug override. Otherwise ``app.debug`` is read from
            configuration (default ``False``).
    """

    __slots__ = (
        "_active_requests",
        "_config",
        "_container",
        "_debug",
        "_environment",
        "_exception_handlers",
        "_max_body_size",
        "_max_concurrent_requests",
        "_middleware",
        "_providers",
        "_providers_booted",
        "_request_semaphore",
        "_request_timeout",
        "_router",
        "_shutdown_hooks",
        "_started",
        "_starting",
        "_startup_hooks",
        "_stopped",
    )

    def __init__(
        self,
        *,
        config: Config | Mapping[str, Any] | None = None,
        container: Container | None = None,
        debug: bool | None = None,
        environment: Environment | None = None,
    ) -> None:
        if config is None:
            resolved_config = Config()
        elif isinstance(config, Config):
            resolved_config = config
        elif isinstance(config, Mapping):
            resolved_config = Config(config)
        else:
            raise TypeError("config must be a Config, mapping, or None")
        if environment is not None and not isinstance(environment, Environment):
            raise TypeError("environment must be an Environment or None")

        requested_debug = (
            resolved_config.get_bool("app.debug", False) if debug is None else bool(debug)
        )
        self._config = resolved_config
        self._container = container if container is not None else Container()
        self._environment = environment
        self._debug = (
            False if environment is not None and environment.is_production else requested_debug
        )
        self._router = Router()
        self._max_body_size = _optional_int(resolved_config.get("server.max_body_size", None))
        self._request_timeout = _optional_float(resolved_config.get("server.request_timeout", None))
        max_requests = _optional_int(resolved_config.get("server.max_concurrent_requests", None))
        self._max_concurrent_requests = max_requests
        self._request_semaphore = (
            asyncio.Semaphore(max_requests) if max_requests is not None else None
        )
        self._active_requests = 0
        self._middleware: list[MiddlewareLike] = []
        self._exception_handlers: dict[type[Exception], ExceptionHandler] = {}
        self._startup_hooks: list[LifecycleHook] = []
        self._shutdown_hooks: list[LifecycleHook] = []
        self._providers: dict[type[ServiceProvider], ServiceProvider] = {}
        self._providers_booted = False
        self._started = False
        self._starting = False
        self._stopped = False

        self._container.instance(Container, self._container)
        self._container.instance(Config, self._config)
        self._container.instance(Application, self)
        if environment is not None:
            self._container.instance(Environment, environment)

    # ------------------------------------------------------------------
    # Configuration and core services
    # ------------------------------------------------------------------

    @property
    def config(self) -> Config:
        """The application configuration."""
        return self._config

    @property
    def container(self) -> Container:
        """The application dependency container."""
        return self._container

    @property
    def router(self) -> Router:
        """The application router."""
        return self._router

    @property
    def environment(self) -> Environment | None:
        """The application environment, when one was supplied."""
        return self._environment

    @property
    def debug(self) -> bool:
        """Whether unhandled error messages are exposed in responses."""
        return self._debug

    @property
    def providers(self) -> tuple[ServiceProvider, ...]:
        """Registered provider instances in registration order."""
        return tuple(self._providers.values())

    @property
    def middleware(self) -> tuple[MiddlewareLike, ...]:
        """Registered middleware in outer-to-inner registration order."""
        return tuple(self._middleware)

    @property
    def is_started(self) -> bool:
        """Whether startup completed and shutdown has not run."""
        return self._started

    @property
    def is_stopped(self) -> bool:
        """Whether the application has been shut down."""
        return self._stopped

    @property
    def active_requests(self) -> int:
        """Number of requests currently inside the application pipeline."""
        return self._active_requests

    @property
    def max_body_size(self) -> int | None:
        """Configured request body limit in bytes, or ``None`` for unlimited."""
        return self._max_body_size

    @property
    def request_timeout(self) -> float | None:
        """Configured request timeout in seconds, or ``None`` for unlimited."""
        return self._request_timeout

    def url_for(self, route_name: str, **params: str | int) -> str:
        """Build a URL for a named route."""
        return self._router.url_for(route_name, **params)

    # ------------------------------------------------------------------
    # Services and providers
    # ------------------------------------------------------------------

    def register_service(
        self,
        abstract: type[Any] | str,
        concrete: Callable[..., Any] | None = None,
        *,
        lifetime: Lifetime = Lifetime.SINGLETON,
    ) -> None:
        """Register a service through the application's existing container."""
        if lifetime is Lifetime.SINGLETON:
            self._container.singleton(abstract, concrete)
        elif lifetime is Lifetime.TRANSIENT:
            self._container.bind(abstract, concrete)
        else:
            raise TypeError(f"Unsupported service lifetime: {lifetime!r}")

    def register_provider(
        self,
        provider: type[ServiceProvider] | ServiceProvider,
    ) -> ServiceProvider:
        """Register one provider and return its instance."""
        registered = self.register_providers(provider)
        return registered[0]

    def register_providers(
        self,
        *providers: type[ServiceProvider] | ServiceProvider,
    ) -> tuple[ServiceProvider, ...]:
        """Register providers with duplicate and dependency validation.

        Registrations run in dependency-first order. ``register()`` executes
        immediately; ``boot()`` is deferred to :meth:`start` /
        :meth:`boot_providers`.
        """
        if self._stopped:
            raise ProviderRegistrationError("Application has been shut down")
        if self._providers_booted:
            raise ProviderRegistrationError("Providers cannot be registered after they have booted")

        instances: list[ServiceProvider] = []
        for provider in providers:
            if inspect.isclass(provider):
                if not issubclass(provider, ServiceProvider):
                    raise ProviderRegistrationError(
                        f"{provider!r} is not a ServiceProvider subclass"
                    )
                instance = provider(self)
            elif isinstance(provider, ServiceProvider):
                if provider.app is not self:
                    raise ProviderRegistrationError(
                        "Provider instance belongs to a different application"
                    )
                instance = provider
            else:
                raise ProviderRegistrationError(
                    f"Providers must be ServiceProvider classes or instances, got "
                    f"{type(provider).__name__}"
                )
            instances.append(instance)

        new_types = [type(instance) for instance in instances]
        if len(set(new_types)) != len(new_types):
            duplicate = next(
                provider_type for provider_type in new_types if new_types.count(provider_type) > 1
            )
            raise ProviderRegistrationError(
                f"Provider already registered in this batch: {duplicate.__qualname__}"
            )
        for provider_type in new_types:
            if provider_type in self._providers:
                raise ProviderRegistrationError(
                    f"Provider already registered: {provider_type.__qualname__}"
                )

        combined = dict(self._providers)
        combined.update(zip(new_types, instances, strict=True))
        ordered = order_providers(combined)
        new_type_set = set(new_types)
        ordered_new = [provider for provider in ordered if type(provider) in new_type_set]

        registered: list[ServiceProvider] = []
        for provider in ordered_new:
            try:
                result: Any = provider.register()
            except Exception as exc:
                raise ProviderError(
                    f"Provider {type(provider).__qualname__} failed to register: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
            if inspect.isawaitable(result):
                close = getattr(result, "close", None)
                if callable(close):
                    close()
                raise ProviderError(
                    f"Provider {type(provider).__qualname__}.register() must be synchronous"
                )
            self._providers[type(provider)] = provider
            registered.append(provider)
        return tuple(registered)

    async def boot_providers(self) -> None:
        """Boot every registered provider once, in dependency-first order."""
        if self._providers_booted:
            return
        for provider in order_providers(self._providers):
            try:
                await self._invoke_callback(provider.boot)
            except Exception as exc:
                raise ProviderError(
                    f"Provider {type(provider).__qualname__} failed to boot: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
        self._providers_booted = True

    # ------------------------------------------------------------------
    # Route registration
    # ------------------------------------------------------------------

    def _route(
        self,
        method: str,
        path: str,
        handler: Handler | None,
        name: str | None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler | RouteDecorator:
        if handler is not None:
            if not callable(handler):
                raise TypeError("Route handler must be callable")
            self._router.add(method, path, handler, name=name, metadata=dict(metadata or {}))
            return handler

        def decorator(func: Handler) -> Handler:
            self._router.add(method, path, func, name=name, metadata=dict(metadata or {}))
            return func

        return decorator

    @overload
    def get(
        self,
        path: str,
        handler: Handler,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler: ...

    @overload
    def get(
        self,
        path: str,
        handler: None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> RouteDecorator: ...

    def get(
        self,
        path: str,
        handler: Handler | None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler | RouteDecorator:
        """Register a GET route, directly or as a decorator."""
        return self._route("GET", path, handler, name, metadata)

    @overload
    def post(
        self,
        path: str,
        handler: Handler,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler: ...

    @overload
    def post(
        self,
        path: str,
        handler: None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> RouteDecorator: ...

    def post(
        self,
        path: str,
        handler: Handler | None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler | RouteDecorator:
        """Register a POST route, directly or as a decorator."""
        return self._route("POST", path, handler, name, metadata)

    @overload
    def put(
        self,
        path: str,
        handler: Handler,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler: ...

    @overload
    def put(
        self,
        path: str,
        handler: None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> RouteDecorator: ...

    def put(
        self,
        path: str,
        handler: Handler | None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler | RouteDecorator:
        """Register a PUT route, directly or as a decorator."""
        return self._route("PUT", path, handler, name, metadata)

    @overload
    def patch(
        self,
        path: str,
        handler: Handler,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler: ...

    @overload
    def patch(
        self,
        path: str,
        handler: None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> RouteDecorator: ...

    def patch(
        self,
        path: str,
        handler: Handler | None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler | RouteDecorator:
        """Register a PATCH route, directly or as a decorator."""
        return self._route("PATCH", path, handler, name, metadata)

    @overload
    def delete(
        self,
        path: str,
        handler: Handler,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler: ...

    @overload
    def delete(
        self,
        path: str,
        handler: None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> RouteDecorator: ...

    def delete(
        self,
        path: str,
        handler: Handler | None = None,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Handler | RouteDecorator:
        """Register a DELETE route, directly or as a decorator."""
        return self._route("DELETE", path, handler, name, metadata)

    # ------------------------------------------------------------------
    # Controllers
    # ------------------------------------------------------------------

    def _resolve_controller(self, controller: type[Controller] | Controller) -> Controller:
        if isinstance(controller, Controller):
            return controller
        if not inspect.isclass(controller) or not issubclass(controller, Controller):
            raise ControllerError(
                "Controllers must be Controller subclasses or Controller instances"
            )
        resolved = self._container.resolve(controller)
        if not isinstance(resolved, Controller):
            raise ControllerError(
                f"Container resolved {controller.__qualname__} to a non-Controller value"
            )
        return resolved

    @staticmethod
    def _controller_path(prefix: str, suffix: str) -> str:
        if not isinstance(prefix, str):
            raise ControllerError("Controller prefixes must be strings")
        cleaned = prefix.strip("/")
        base = f"/{cleaned}" if cleaned else ""
        if not suffix:
            return base or "/"
        return f"{base}{suffix}" if base else suffix

    def controller(
        self,
        prefix: str,
        controller: type[Controller] | Controller,
        *,
        only: Iterable[str] | None = None,
        exclude: Iterable[str] | None = None,
    ) -> Controller:
        """Register conventional controller actions under ``prefix``.

        Supported actions are ``index``, ``show``, ``store``, ``update``, and
        ``destroy``. Missing methods are skipped unless explicitly requested in
        ``only``. Unknown action names raise :class:`ControllerError`.
        """
        only_set = set(only) if only is not None else None
        exclude_set = set(exclude) if exclude is not None else set()
        requested = (only_set or set()) | exclude_set
        unknown = requested - set(CONVENTIONAL_ACTIONS)
        if unknown:
            raise ControllerError("Unknown controller actions: " + ", ".join(sorted(unknown)))

        instance = self._resolve_controller(controller)
        for action, routes in CONVENTIONAL_ACTIONS.items():
            if only_set is not None and action not in only_set:
                continue
            if action in exclude_set:
                continue
            action_handler = getattr(instance, action, None)
            if not callable(action_handler):
                if only_set is not None and action in only_set:
                    raise ControllerError(
                        f"Controller {type(instance).__qualname__} has no "
                        f"callable action {action!r}"
                    )
                continue
            for method, suffix in routes:
                self._router.add(
                    method,
                    self._controller_path(prefix, suffix),
                    action_handler,
                )
        return instance

    def controller_action(
        self,
        method: str,
        path: str,
        controller: type[Controller] | Controller,
        action: str,
        *,
        name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Route:
        """Register one controller action explicitly."""
        instance = self._resolve_controller(controller)
        action_handler = getattr(instance, action, None)
        if not callable(action_handler):
            raise ControllerError(
                f"Controller {type(instance).__qualname__} has no callable action {action!r}"
            )
        return self._router.add(
            method,
            path,
            action_handler,
            name=name,
            metadata=dict(metadata or {}),
        )

    # ------------------------------------------------------------------
    # Middleware and exception handlers
    # ------------------------------------------------------------------

    def add_middleware(self, middleware: MiddlewareLike) -> None:
        """Register middleware. The first registered middleware is outermost."""
        handle = getattr(middleware, "handle", None)
        if not callable(handle) and not callable(middleware):
            raise TypeError(
                "Middleware must expose an async handle(request, call_next) method "
                "or be an async callable"
            )
        self._middleware.append(middleware)

    def add_exception_handler(
        self,
        exception_type: type[Exception],
        handler: ExceptionHandler,
    ) -> None:
        """Register a handler for an exception class (including subclasses)."""
        if not inspect.isclass(exception_type) or not issubclass(exception_type, Exception):
            raise TypeError("exception_type must be an Exception subclass")
        if not callable(handler):
            raise TypeError("Exception handler must be callable")
        self._exception_handlers[exception_type] = handler

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_startup(self, callback: LifecycleHook) -> LifecycleHook:
        """Register a startup hook; usable as a decorator."""
        if not callable(callback):
            raise TypeError("Startup hooks must be callable")
        self._startup_hooks.append(callback)
        return callback

    def on_shutdown(self, callback: LifecycleHook) -> LifecycleHook:
        """Register a shutdown hook, run in reverse registration order."""
        if not callable(callback):
            raise TypeError("Shutdown hooks must be callable")
        self._shutdown_hooks.append(callback)
        return callback

    async def start(self) -> None:
        """Run startup hooks once.

        Raises:
            LifecycleError: If the application was already stopped or is
                currently starting.
        """
        if self._stopped:
            raise LifecycleError("Application has been shut down and cannot be restarted")
        if self._started:
            return
        if self._starting:
            raise LifecycleError("Application startup is already in progress")
        self._starting = True
        try:
            for hook in self._startup_hooks:
                await self._invoke_callback(hook)
            await self.boot_providers()
        except BaseException:
            self._starting = False
            await self._cleanup_after_failed_start()
            raise
        self._starting = False
        self._started = True

    async def shutdown(self) -> None:
        """Run shutdown hooks and close the container once.

        Shutdown hooks run in reverse order. Every hook is attempted even if an
        earlier hook fails; the first failure is re-raised after cleanup.
        Calling :meth:`shutdown` before :meth:`start` is a no-op.
        """
        if self._stopped:
            return
        if self._starting:
            raise LifecycleError("Cannot shut down an application during startup")
        if not self._started:
            return

        errors: list[BaseException] = []
        for hook in reversed(self._shutdown_hooks):
            try:
                await self._invoke_callback(hook)
            except Exception as exc:
                logger.exception("Application shutdown hook failed")
                errors.append(exc)
        try:
            self._container.close()
        except Exception as exc:
            logger.exception("Container cleanup failed")
            errors.append(exc)

        self._started = False
        self._stopped = True
        if errors:
            raise errors[0]

    async def _cleanup_after_failed_start(self) -> None:
        for hook in reversed(self._shutdown_hooks):
            try:
                await self._invoke_callback(hook)
            except Exception:
                logger.exception("Cleanup after failed startup failed")
        try:
            self._container.close()
        except Exception:
            logger.exception("Container cleanup after failed startup failed")
        self._started = False
        self._stopped = True

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[Application]:
        """Run the application lifecycle as an async context manager."""
        await self.start()
        try:
            yield self
        finally:
            await self.shutdown()

    # ------------------------------------------------------------------
    # ASGI
    # ------------------------------------------------------------------

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve an ASGI HTTP or lifespan scope."""
        scope_type = scope.get("type")
        if scope_type == "http":
            await self._handle_http(scope, receive, send)
        elif scope_type == "lifespan":
            await self._handle_lifespan(scope, receive, send)
        else:
            raise RuntimeError(f"Unsupported ASGI scope type: {scope_type!r}")

    async def _handle_http(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            request = await Request.from_scope(
                scope,
                receive,
                max_body_size=self._max_body_size,
            )
        except HTTPException as exc:
            response = await self._handle_exception(Request(), exc)
            await self._send_response(scope, response, send)
            return
        response = await self.handle_request(request)
        await self._send_response(scope, response, send)

    async def _send_response(self, scope: Scope, response: Response, send: Send) -> None:
        if isinstance(response, StreamingResponse):
            headers = response.headers.copy()
            headers.remove("content-length")
            await send(
                {
                    "type": "http.response.start",
                    "status": response.status_code,
                    "headers": headers.to_asgi(),
                }
            )
            if scope.get("method") != "HEAD":
                async for chunk in response.body_iterator:
                    if chunk:
                        await send({"type": "http.response.body", "body": chunk, "more_body": True})
            await send({"type": "http.response.body", "body": b"", "more_body": False})
            return

        headers = response.headers.copy()
        body = response.body
        status_code = response.status_code
        if status_code < 200 or status_code in (204, 304):
            body = b""
            headers.remove("content-length")
        elif "content-length" not in headers:
            headers.set("Content-Length", str(len(body)))
        if scope.get("method") == "HEAD":
            body = b""

        message: Message = {
            "type": "http.response.start",
            "status": status_code,
            "headers": headers.to_asgi(),
        }
        await send(message)
        await send({"type": "http.response.body", "body": body})

    async def _handle_lifespan(self, scope: Scope, receive: Receive, send: Send) -> None:
        while True:
            message = await receive()
            message_type = message.get("type")
            if message_type == "lifespan.startup":
                try:
                    await self.start()
                except Exception as exc:
                    logger.exception("Application startup failed")
                    await send(
                        {
                            "type": "lifespan.startup.failed",
                            "message": f"{type(exc).__name__}: {exc}",
                        }
                    )
                    return
                await send({"type": "lifespan.startup.complete"})
            elif message_type == "lifespan.shutdown":
                try:
                    await self.shutdown()
                except Exception as exc:
                    logger.exception("Application shutdown failed")
                    await send(
                        {
                            "type": "lifespan.shutdown.failed",
                            "message": f"{type(exc).__name__}: {exc}",
                        }
                    )
                    return
                await send({"type": "lifespan.shutdown.complete"})
                return
            else:
                raise RuntimeError(f"Unexpected ASGI lifespan message: {message_type!r}")

    async def handle_request(self, request: Request) -> Response:
        """Run middleware and routing for an already-built request.

        All exceptions are converted to responses. This method is public for
        embedding and deterministic tests.
        """
        request.state["app"] = self
        if self._max_body_size is not None and len(request.body) > self._max_body_size:
            return await self._handle_exception(
                request,
                HTTPException(413, "Request body is too large"),
            )
        self._active_requests += 1
        try:
            value = await self._run_with_limits(request)
            return self._to_response(value)
        except Exception as exc:
            return await self._handle_exception(request, exc)
        finally:
            self._active_requests -= 1

    async def _run_with_limits(self, request: Request) -> Any:
        async def invoke() -> Any:
            if self._request_semaphore is None:
                return await self._run_pipeline(request)
            async with self._request_semaphore:
                return await self._run_pipeline(request)

        if self._request_timeout is None:
            return await invoke()
        try:
            async with asyncio.timeout(self._request_timeout):
                return await invoke()
        except TimeoutError as exc:
            raise HTTPException(504, "Request timed out") from exc

    async def _run_pipeline(self, request: Request) -> Response:
        async def endpoint(req: Request) -> Response:
            return await self._dispatch(req)

        chain: Callable[[Request], Awaitable[Response]] = endpoint
        for middleware in reversed(self._middleware):
            chain = self._wrap_middleware(middleware, chain)
        return await chain(request)

    def _wrap_middleware(
        self,
        middleware: MiddlewareLike,
        next_handler: Callable[[Request], Awaitable[Response]],
    ) -> Callable[[Request], Awaitable[Response]]:
        async def call_next(request: Request) -> Response:
            return await next_handler(request)

        async def invoke(request: Request) -> Response:
            handle = getattr(middleware, "handle", None)
            if callable(handle):
                result = handle(request, call_next)
            else:
                invoker = cast(MiddlewareCallable, middleware)
                result = invoker(request, call_next)
            if not inspect.isawaitable(result):
                raise HandlerError(
                    f"Middleware {middleware!r} must be asynchronous and return a Response"
                )
            value = await result
            return self._to_response(value)

        return invoke

    async def _dispatch(self, request: Request) -> Response:
        match = self._router.match(request.method, request.path)
        request._set_path_params(match.path_params)
        request.state["route"] = match.route
        request.state["route_name"] = match.route.name
        request.state["route_path"] = match.route.path
        value = await self._invoke_handler(match.route.handler, request)
        return self._to_response(value)

    async def _invoke_handler(self, handler: Handler, request: Request) -> Any:
        try:
            signature = inspect.signature(handler)
            hints = inspect.get_annotations(handler, eval_str=True)
        except (TypeError, ValueError, NameError) as exc:
            raise HandlerError(f"Cannot inspect route handler {handler!r}: {exc}") from exc

        args: list[Any] = []
        kwargs: dict[str, Any] = {}
        for parameter in signature.parameters.values():
            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                raise HandlerError(
                    f"Route handler {handler!r} cannot use *args or **kwargs parameters"
                )

            annotation = hints.get(parameter.name, parameter.annotation)
            if annotation is not inspect.Parameter.empty and _is_request_type(annotation):
                value: Any = request
            elif parameter.name in request.path_params:
                value = request.path_params[parameter.name]
            elif annotation is not inspect.Parameter.empty:
                try:
                    value = self._container.resolve(annotation)
                except ContainerError:
                    if parameter.default is inspect.Parameter.empty:
                        raise
                    value = parameter.default
            elif parameter.default is not inspect.Parameter.empty:
                value = parameter.default
            else:
                raise HandlerError(
                    f"Cannot inject parameter {parameter.name!r} of handler {handler!r}: "
                    "annotate it or provide a default"
                )

            if parameter.kind is inspect.Parameter.POSITIONAL_ONLY:
                args.append(value)
            else:
                kwargs[parameter.name] = value

        if _is_async_callable(handler):
            result = handler(*args, **kwargs)
        else:
            result = await asyncio.to_thread(handler, *args, **kwargs)
        if inspect.isawaitable(result):
            result = await result
        return result

    def _to_response(self, value: Any) -> Response:
        if isinstance(value, Response):
            return value
        if value is None:
            return Response(status_code=204)
        if isinstance(value, Mapping):
            return JSONResponse(dict(value))
        if isinstance(value, (list, tuple)):
            return JSONResponse(list(value))
        if isinstance(value, str):
            return TextResponse(value)
        if isinstance(value, (bool, int, float)):
            return JSONResponse(value)
        raise HandlerError(f"Unsupported response value type: {type(value).__name__}")

    async def _handle_exception(self, request: Request, exc: Exception) -> Response:
        handler = self._find_exception_handler(type(exc))
        if handler is not None:
            try:
                value = await self._invoke_callback(handler, request, exc)
                return self._to_response(value)
            except Exception as handler_error:
                logger.exception("Exception handler failed")
                return self._internal_error(handler_error)

        if isinstance(exc, HTTPException):
            return JSONResponse(
                {"detail": exc.detail},
                status_code=exc.status_code,
                headers=exc.headers,
            )

        logger.error(
            "Unhandled exception while handling %s %s",
            request.method,
            request.path,
            exc_info=exc,
        )
        return self._internal_error(exc)

    def _find_exception_handler(self, exception_type: type[Exception]) -> ExceptionHandler | None:
        for candidate in exception_type.__mro__:
            handler = self._exception_handlers.get(candidate)
            if handler is not None:
                return handler
        return None

    def _internal_error(self, exc: BaseException) -> Response:
        detail = f"{type(exc).__name__}: {exc}" if self._debug else "Internal Server Error"
        return JSONResponse({"detail": detail}, status_code=500)

    async def _invoke_callback(
        self,
        callback: Callable[..., Any],
        *args: Any,
    ) -> Any:
        if _is_async_callable(callback):
            result = callback(*args)
        else:
            result = await asyncio.to_thread(callback, *args)
        if inspect.isawaitable(result):
            result = await result
        return result

    def __repr__(self) -> str:
        return (
            f"Application(routes={len(self._router)}, debug={self._debug}, "
            f"started={self._started}, stopped={self._stopped})"
        )

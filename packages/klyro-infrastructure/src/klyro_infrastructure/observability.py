from __future__ import annotations

import asyncio
import inspect
import json
import logging
import re
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable
from uuid import uuid4

from klyro.http import Request, Response
from klyro.middleware import NextHandler
from klyro_infrastructure.exceptions import InfrastructureError

__all__ = [
    "DatabasePoolMetrics",
    "ErrorReporter",
    "HealthRegistry",
    "HealthReport",
    "HealthResult",
    "InMemoryMetrics",
    "JsonFormatter",
    "Metrics",
    "NoopErrorReporter",
    "NoopMetrics",
    "ObservabilityError",
    "ObservabilityMiddleware",
    "OpenTelemetryTracer",
    "QueueMetrics",
    "Tracer",
]

logger = logging.getLogger("klyro.observability")

_request_id: ContextVar[str | None] = ContextVar("klyro_request_id", default=None)
_correlation_id: ContextVar[str | None] = ContextVar("klyro_correlation_id", default=None)
_METRIC_NAME = re.compile(r"^[A-Za-z_:][A-Za-z0-9_:.]*$")
_LABEL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ObservabilityError(InfrastructureError):
    """Raised for observability configuration or export failures."""


def current_request_id() -> str | None:
    return _request_id.get()


def current_correlation_id() -> str | None:
    return _correlation_id.get()


def _bind(request_id: str, correlation_id: str) -> tuple[Token[str | None], Token[str | None]]:
    return (_request_id.set(request_id), _correlation_id.set(correlation_id))


@contextmanager
def request_context(
    request_id: str | None = None,
    correlation_id: str | None = None,
) -> Any:
    """Bind correlation IDs for background work, jobs, and scripts."""
    request_value = request_id or uuid4().hex
    correlation_value = correlation_id or request_value
    tokens = _bind(request_value, correlation_value)
    try:
        yield request_value, correlation_value
    finally:
        _reset(tokens)


def _reset(tokens: tuple[Token[str | None], Token[str | None]]) -> None:
    _request_id.reset(tokens[0])
    _correlation_id.reset(tokens[1])


class JsonFormatter(logging.Formatter):
    """Minimal structured JSON log formatter with correlation IDs."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = current_request_id()
        correlation_id = current_correlation_id()
        if request_id:
            payload["request_id"] = request_id
        if correlation_id:
            payload["correlation_id"] = correlation_id
        for key in ("method", "status", "duration_ms"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(*, level: str = "INFO", json_output: bool = True) -> None:
    """Install one root handler with the selected formatter."""
    root = logging.getLogger()
    root.setLevel(level.upper())
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler()
    handler.setFormatter(
        JsonFormatter() if json_output else logging.Formatter("%(levelname)s %(name)s: %(message)s")
    )
    root.addHandler(handler)


def _validate_metric(name: str, labels: Mapping[str, str] | None) -> None:
    if not _METRIC_NAME.fullmatch(name):
        raise ObservabilityError(f"Invalid metric name: {name!r}")
    for key, value in (labels or {}).items():
        if not _LABEL_NAME.fullmatch(key):
            raise ObservabilityError(f"Invalid metric label name: {key!r}")
        if not isinstance(value, str) or len(value) > 128 or any(ord(ch) < 32 for ch in value):
            raise ObservabilityError(f"Invalid metric label value for {key!r}")


@dataclass(frozen=True, slots=True)
class MetricPoint:
    name: str
    labels: Mapping[str, str]
    value: float


@dataclass(frozen=True, slots=True)
class MetricsSnapshot:
    counters: tuple[MetricPoint, ...]
    gauges: tuple[MetricPoint, ...]
    histograms: tuple[MetricPoint, ...]


@runtime_checkable
class Metrics(Protocol):
    def increment(
        self, name: str, value: float = 1, *, labels: Mapping[str, str] | None = None
    ) -> None: ...
    def gauge(
        self, name: str, value: float, *, labels: Mapping[str, str] | None = None
    ) -> None: ...
    def observe(
        self, name: str, value: float, *, labels: Mapping[str, str] | None = None
    ) -> None: ...
    def snapshot(self) -> MetricsSnapshot: ...


class NoopMetrics:
    def increment(
        self, name: str, value: float = 1, *, labels: Mapping[str, str] | None = None
    ) -> None:
        return None

    def gauge(self, name: str, value: float, *, labels: Mapping[str, str] | None = None) -> None:
        return None

    def observe(self, name: str, value: float, *, labels: Mapping[str, str] | None = None) -> None:
        return None

    def snapshot(self) -> MetricsSnapshot:
        return MetricsSnapshot((), (), ())


class InMemoryMetrics:
    """Thread-safe metrics sink suitable for tests and diagnostics."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}
        self._gauges: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}
        self._histograms: dict[tuple[str, tuple[tuple[str, str], ...]], list[float]] = {}

    def increment(
        self, name: str, value: float = 1, *, labels: Mapping[str, str] | None = None
    ) -> None:
        _validate_metric(name, labels)
        key = (name, tuple(sorted((labels or {}).items())))
        with self._lock:
            self._counters[key] = self._counters.get(key, 0.0) + value

    def gauge(self, name: str, value: float, *, labels: Mapping[str, str] | None = None) -> None:
        _validate_metric(name, labels)
        key = (name, tuple(sorted((labels or {}).items())))
        with self._lock:
            self._gauges[key] = value

    def observe(self, name: str, value: float, *, labels: Mapping[str, str] | None = None) -> None:
        _validate_metric(name, labels)
        key = (name, tuple(sorted((labels or {}).items())))
        with self._lock:
            self._histograms.setdefault(key, []).append(value)

    def snapshot(self) -> MetricsSnapshot:
        with self._lock:
            counters = tuple(
                MetricPoint(name, dict(labels), value)
                for (name, labels), value in sorted(self._counters.items())
            )
            gauges = tuple(
                MetricPoint(name, dict(labels), value)
                for (name, labels), value in sorted(self._gauges.items())
            )
            histograms: list[MetricPoint] = []
            for (name, labels), values in sorted(self._histograms.items()):
                if values:
                    histograms.append(MetricPoint(name, dict(labels), sum(values) / len(values)))
            return MetricsSnapshot(counters, gauges, tuple(histograms))


@dataclass(frozen=True, slots=True)
class HealthResult:
    name: str
    healthy: bool
    critical: bool
    error: str | None = None


@dataclass(frozen=True, slots=True)
class HealthReport:
    healthy: bool
    results: tuple[HealthResult, ...]

    @property
    def ready(self) -> bool:
        return self.healthy


HealthCheck = Callable[[], bool | Awaitable[bool]]


class HealthRegistry:
    """Register database/cache/queue/storage and application readiness checks."""

    def __init__(self, *, timeout: float = 5.0) -> None:
        self.timeout = timeout
        self._checks: dict[str, tuple[HealthCheck, bool]] = {}

    def register(self, name: str, check: HealthCheck, *, critical: bool = True) -> None:
        if not name or not callable(check):
            raise ObservabilityError("Health checks require a name and callable")
        if name in self._checks:
            raise ObservabilityError(f"Health check already registered: {name!r}")
        self._checks[name] = (check, critical)

    async def _run(self, name: str, check: HealthCheck) -> HealthResult:
        try:
            if inspect.iscoroutinefunction(check):
                result = await asyncio.wait_for(check(), timeout=self.timeout)
            else:
                result = await asyncio.wait_for(asyncio.to_thread(check), timeout=self.timeout)
            return HealthResult(name=name, healthy=bool(result), critical=True)
        except Exception as exc:
            return HealthResult(
                name=name,
                healthy=False,
                critical=True,
                error=type(exc).__name__,
            )

    async def check(self) -> HealthReport:
        results: list[HealthResult] = []
        for name, (check, critical) in self._checks.items():
            result = await self._run(name, check)
            results.append(
                HealthResult(
                    name=result.name,
                    healthy=result.healthy,
                    critical=critical,
                    error=result.error,
                )
            )
        return HealthReport(
            healthy=all(result.healthy for result in results if result.critical),
            results=tuple(results),
        )

    async def liveness(self) -> bool:
        return True

    async def readiness(self) -> bool:
        return (await self.check()).ready


class Tracer(ABC):
    @abstractmethod
    def span(self, name: str, *, attributes: Mapping[str, Any] | None = None) -> Any: ...


class _NullSpan:
    def set_attribute(self, key: str, value: Any) -> None:
        return None

    def record_exception(self, exc: BaseException) -> None:
        return None


class NullTracer(Tracer):
    @asynccontextmanager
    async def span(
        self,
        name: str,
        *,
        attributes: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[_NullSpan]:
        del name, attributes
        yield _NullSpan()


class OpenTelemetryTracer(Tracer):
    """Optional OpenTelemetry tracer using the API and configured provider."""

    def __init__(self, *, service_name: str = "klyro-app") -> None:
        try:
            from opentelemetry import trace
        except ImportError as exc:
            raise ObservabilityError("Install klyro-infrastructure[otel] to use tracing") from exc
        self._tracer = trace.get_tracer(service_name)

    @asynccontextmanager
    async def span(
        self,
        name: str,
        *,
        attributes: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[Any]:
        with self._tracer.start_as_current_span(name) as span:
            for key, value in (attributes or {}).items():
                span.set_attribute(key, value)
            try:
                yield span
            except Exception as exc:
                span.record_exception(exc)
                raise


@runtime_checkable
class ErrorReporter(Protocol):
    def capture_exception(
        self,
        exc: BaseException,
        *,
        context: Mapping[str, Any] | None = None,
    ) -> Any: ...


class NoopErrorReporter:
    def capture_exception(
        self,
        exc: BaseException,
        *,
        context: Mapping[str, Any] | None = None,
    ) -> None:
        return None


class LoggingErrorReporter:
    def capture_exception(
        self,
        exc: BaseException,
        *,
        context: Mapping[str, Any] | None = None,
    ) -> None:
        del context
        logger.error("Unhandled infrastructure application error: %s", type(exc).__name__)


def _client_id(request: Request, header: str) -> str:
    value = request.headers.get(header)
    if value and len(value) <= 128 and not any(ord(ch) < 32 for ch in value):
        return value
    return uuid4().hex


class ObservabilityMiddleware:
    """Assign request/correlation IDs and emit metrics/logs/traces."""

    def __init__(
        self,
        *,
        metrics: Metrics | None = None,
        tracer: Tracer | None = None,
        error_reporter: ErrorReporter | None = None,
        logger_: logging.Logger | None = None,
    ) -> None:
        self.metrics = metrics or NoopMetrics()
        self.tracer = tracer or NullTracer()
        self.error_reporter = error_reporter or NoopErrorReporter()
        self.logger = logger_ or logger

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        request_id = _client_id(request, "x-request-id")
        correlation_id = _client_id(request, "x-correlation-id") or request_id
        request.state["request_id"] = request_id
        request.state["correlation_id"] = correlation_id
        tokens = _bind(request_id, correlation_id)
        start = time.perf_counter()
        status = 500
        span: Any = None
        try:
            async with self.tracer.span(
                "http.server.request",
                attributes={"http.method": request.method},
            ) as active_span:
                span = active_span
                response = await call_next(request)
                status = response.status_code
                if span is not None:
                    span.set_attribute("http.status_code", status)
                response.headers.set("X-Request-ID", request_id)
                response.headers.set("X-Correlation-ID", correlation_id)
                return response
        except Exception as exc:
            self.error_reporter.capture_exception(
                exc,
                context={"request_id": request_id, "correlation_id": correlation_id},
            )
            self.logger.error(
                "request failed",
                extra={"method": request.method, "status": status},
                exc_info=True,
            )
            raise
        finally:
            duration = time.perf_counter() - start
            self.metrics.increment(
                "http.server.requests",
                labels={"method": request.method, "status": str(status)},
            )
            self.metrics.observe("http.server.duration", duration)
            self.logger.info(
                "request completed",
                extra={
                    "method": request.method,
                    "status": status,
                    "duration_ms": round(duration * 1000, 3),
                },
            )
            _reset(tokens)


class DatabasePoolMetrics:
    """Read SQLAlchemy pool counters without opening a connection."""

    @staticmethod
    def collect(manager: Any, metrics: Metrics) -> None:
        for name in manager.connection_names:
            engine = manager.engine(name)
            pool = engine.pool
            label = {"connection": name}
            for attribute, metric in (
                ("size", "database.pool.size"),
                ("checkedin", "database.pool.checked_in"),
                ("checkedout", "database.pool.checked_out"),
                ("overflow", "database.pool.overflow"),
            ):
                value = getattr(pool, attribute, None)
                if callable(value):
                    try:
                        metrics.gauge(metric, float(value()), labels=label)
                    except Exception:  # nosec B112
                        # One failed callback must not hide healthy metrics.
                        continue


class QueueMetrics:
    @staticmethod
    async def collect(manager: Any, metrics: Metrics) -> None:
        metrics.gauge(
            "queue.size", float(await manager.size()), labels={"queue": manager.config.queue}
        )
        metrics.gauge(
            "queue.failed",
            float(len(await manager.failed())),
            labels={"queue": manager.config.queue},
        )

from __future__ import annotations

import json
import logging

import pytest

from klyro import Request, Response
from klyro_infrastructure import (
    DatabasePoolMetrics,
    HealthRegistry,
    InMemoryMetrics,
    JsonFormatter,
    NoopErrorReporter,
    NoopMetrics,
    NullTracer,
    ObservabilityError,
    ObservabilityMiddleware,
    OpenTelemetryTracer,
    QueueConfig,
    QueueMetrics,
    current_correlation_id,
    current_request_id,
    request_context,
)


class CapturingReporter:
    def __init__(self) -> None:
        self.exceptions: list[BaseException] = []

    def capture_exception(self, exc: BaseException, *, context: object = None) -> None:
        self.exceptions.append(exc)


async def test_metrics_validation_and_snapshot() -> None:
    metrics = InMemoryMetrics()
    metrics.increment("requests", 2, labels={"method": "GET"})
    metrics.increment("requests", 1, labels={"method": "GET"})
    metrics.gauge("queue.size", 4)
    metrics.observe("duration", 0.5)
    snapshot = metrics.snapshot()

    assert snapshot.counters[0].value == 3
    assert snapshot.gauges[0].value == 4
    assert snapshot.histograms[0].value == 0.5
    with pytest.raises(ObservabilityError, match="metric name"):
        metrics.increment("bad name")
    with pytest.raises(ObservabilityError, match="label name"):
        metrics.gauge("valid", 1, labels={"bad-label": "x"})


async def test_health_registry_and_readiness() -> None:
    async def healthy() -> bool:
        return True

    async def failing() -> bool:
        raise RuntimeError("database unavailable")

    registry = HealthRegistry(timeout=0.1)
    registry.register("cache", healthy)
    registry.register("database", failing, critical=False)
    report = await registry.check()
    assert report.healthy is True
    assert {result.name for result in report.results} == {"cache", "database"}
    assert report.ready is True
    assert await registry.readiness() is True
    assert await registry.liveness() is True

    registry2 = HealthRegistry(timeout=0.1)
    registry2.register("critical", failing)
    report2 = await registry2.check()
    assert report2.healthy is False
    assert report2.results[0].error == "RuntimeError"
    with pytest.raises(ObservabilityError, match="already registered"):
        registry2.register("critical", healthy)


async def test_request_context_and_json_formatter() -> None:
    with request_context("req-1", "corr-1"):
        assert current_request_id() == "req-1"
        assert current_correlation_id() == "corr-1"
        record = logging.LogRecord(
            "test",
            logging.INFO,
            __file__,
            1,
            "hello",
            (),
            None,
        )
        payload = json.loads(JsonFormatter().format(record))
        assert payload["request_id"] == "req-1"
        assert payload["correlation_id"] == "corr-1"
        assert payload["message"] == "hello"


async def test_middleware_ids_metrics_and_errors() -> None:
    metrics = InMemoryMetrics()
    reporter = CapturingReporter()
    middleware = ObservabilityMiddleware(metrics=metrics, error_reporter=reporter)
    request = Request(
        method="GET",
        path="/",
        headers={"x-request-id": "request-123", "x-correlation-id": "correlation-123"},
    )

    async def next_handler(_: Request) -> Response:
        return Response("ok")

    response = await middleware.handle(request, next_handler)

    assert response.headers["x-request-id"] == "request-123"
    assert response.headers["x-correlation-id"] == "correlation-123"
    assert request.state["request_id"] == "request-123"
    snapshot = metrics.snapshot()
    assert any(
        point.name == "http.server.requests" and point.labels["status"] == "200"
        for point in snapshot.counters
    )

    error_request = Request(method="GET", path="/fail")

    async def failing(_: Request) -> Response:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        await middleware.handle(error_request, failing)
    assert len(reporter.exceptions) == 1


async def test_database_pool_and_queue_metrics() -> None:
    class Pool:
        def size(self) -> int:
            return 5

        def checkedin(self) -> int:
            return 2

        def checkedout(self) -> int:
            return 3

        def overflow(self) -> int:
            return 1

    class Engine:
        pool = Pool()

    class Database:
        connection_names = ("default",)

        def engine(self, name: str) -> Engine:
            assert name == "default"
            return Engine()

    class Queue:
        config = QueueConfig(driver="memory")

        async def size(self) -> int:
            return 7

        async def failed(self) -> tuple[object, ...]:
            return (object(),)

    metrics = InMemoryMetrics()
    DatabasePoolMetrics.collect(Database(), metrics)
    await QueueMetrics.collect(Queue(), metrics)
    snapshot = metrics.snapshot()
    assert {point.name for point in snapshot.gauges} >= {
        "database.pool.size",
        "database.pool.checked_out",
        "queue.size",
        "queue.failed",
    }


async def test_tracing_noop_and_telemetry_adapter() -> None:
    async with NullTracer().span("noop", attributes={"key": "value"}) as span:
        span.set_attribute("other", 1)
        span.record_exception(RuntimeError("ignored"))

    async with OpenTelemetryTracer(service_name="klyro-test").span(
        "telemetry", attributes={"component": "test"}
    ) as otel_span:
        otel_span.set_attribute("attempt", 1)

    with pytest.raises(RuntimeError, match="telemetry failure"):
        async with OpenTelemetryTracer(service_name="klyro-test").span("failure"):
            raise RuntimeError("telemetry failure")


async def test_noop_observability_implementations() -> None:
    metrics = NoopMetrics()
    metrics.increment("ignored")
    metrics.gauge("ignored", 1)
    metrics.observe("ignored", 1)
    assert metrics.snapshot().counters == ()
    assert NoopErrorReporter().capture_exception(RuntimeError("ignored")) is None

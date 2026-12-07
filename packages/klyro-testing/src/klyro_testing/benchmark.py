from __future__ import annotations

import asyncio
import gc
import importlib.metadata
import os
import platform
import statistics
import sys
import tempfile
import time
import tracemalloc
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from klyro import Application, Container, JSONResponse, Request
from klyro.routing import Router
from klyro_database import Base, Mapped, Model, String, mapped_column
from klyro_infrastructure import CacheStoreConfig, InMemoryCache, QueueConfig, QueueManager
from klyro_infrastructure.queue import InMemoryQueue, Job, JobRegistry

__all__ = [
    "BenchmarkResult",
    "benchmark_environment",
    "compare_results",
    "run_benchmarks",
]


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    name: str
    iterations: int
    total_seconds: float
    operations_per_second: float
    mean_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    peak_memory_kb: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _latency_summary(
    name: str, samples: list[float], total: float, memory: float | None
) -> BenchmarkResult:
    ordered = sorted(samples)
    count = len(ordered)

    def percentile(value: float) -> float:
        index = min(count - 1, max(0, round((value / 100) * (count - 1))))
        return ordered[index] * 1000

    return BenchmarkResult(
        name=name,
        iterations=count,
        total_seconds=total,
        operations_per_second=count / total if total else 0.0,
        mean_ms=(statistics.fmean(samples) * 1000) if samples else 0.0,
        p50_ms=percentile(50),
        p95_ms=percentile(95),
        p99_ms=percentile(99),
        peak_memory_kb=None if memory is None else memory / 1024,
    )


def _measure(
    name: str,
    operation: Callable[[], Any],
    *,
    iterations: int,
) -> BenchmarkResult:
    gc.collect()
    samples: list[float] = []
    for _ in range(min(20, iterations)):
        operation()
    started_total = time.perf_counter()
    for _ in range(iterations):
        started = time.perf_counter()
        operation()
        samples.append(time.perf_counter() - started)
    return _latency_summary(name, samples, time.perf_counter() - started_total, None)


async def _measure_async(
    name: str,
    operation: Callable[[], Awaitable[Any]],
    *,
    iterations: int,
    memory: bool = False,
) -> BenchmarkResult:
    gc.collect()
    for _ in range(min(10, iterations)):
        await operation()
    if memory:
        if not tracemalloc.is_tracing():
            tracemalloc.start()
        tracemalloc.reset_peak()
    samples: list[float] = []
    started_total = time.perf_counter()
    for _ in range(iterations):
        started = time.perf_counter()
        await operation()
        samples.append(time.perf_counter() - started)
    total = time.perf_counter() - started_total
    peak = None
    if memory:
        _current, peak_value = tracemalloc.get_traced_memory()
        peak = peak_value
    return _latency_summary(name, samples, total, peak)


def benchmark_environment() -> dict[str, Any]:
    versions: dict[str, str] = {}
    for distribution in (
        "klyro-core",
        "klyro-database",
        "klyro-infrastructure",
        "klyro-security",
        "klyro-view",
        "klyro-api",
        "klyro-vite",
        "klyro-testing",
    ):
        try:
            versions[distribution] = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            versions[distribution] = "not-installed"
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "packages": versions,
    }


def _router_benchmarks(iterations: int) -> list[BenchmarkResult]:
    router = Router()
    for index in range(100):
        router.add("GET", f"/static/{index}", lambda: None, name=f"static-{index}")
    router.add("GET", "/users/{user_id:int}/posts/{post_id:int}", lambda: None, name="dynamic")
    static_path = "/static/50"
    dynamic_path = "/users/123/posts/456"
    return [
        _measure("router.static", lambda: router.match("GET", static_path), iterations=iterations),
        _measure(
            "router.dynamic", lambda: router.match("GET", dynamic_path), iterations=iterations
        ),
    ]


def _application_benchmarks(iterations: int) -> list[BenchmarkResult]:
    app = Application()

    @app.get("/a", name="a")
    async def a() -> JSONResponse:
        return JSONResponse({"ok": True})

    @app.get("/users/{user_id:int}", name="user")
    async def user(user_id: int) -> JSONResponse:
        return JSONResponse({"id": user_id})

    async def request_static() -> None:
        response = await app.handle_request(Request(path="/a"))
        if response.status_code != 200:
            raise RuntimeError(f"Static benchmark request failed: {response.status_code}")

    async def request_dynamic() -> None:
        response = await app.handle_request(Request(path="/users/42"))
        if response.status_code != 200:
            raise RuntimeError(f"Dynamic benchmark request failed: {response.status_code}")

    async def run() -> list[BenchmarkResult]:
        return [
            await _measure_async("http.static", request_static, iterations=iterations),
            await _measure_async("http.dynamic", request_dynamic, iterations=iterations),
        ]

    return asyncio.run(run())


def _dependency_benchmarks(iterations: int) -> list[BenchmarkResult]:
    class Service:
        pass

    container = Container()
    container.instance(Service, Service())
    return [
        _measure("di.instance", lambda: container.resolve(Service), iterations=iterations),
    ]


async def _cache_benchmark(iterations: int) -> BenchmarkResult:
    cache = InMemoryCache(CacheStoreConfig(driver="memory", prefix="bench"))
    await cache.start()

    async def op() -> None:
        await cache.set("key", {"value": 1}, ttl=30)
        await cache.get("key")

    try:
        return await _measure_async("cache.memory", op, iterations=iterations)
    finally:
        await cache.close()


class BenchmarkWidget(Model):
    __tablename__ = "benchmark_widgets"

    name: Mapped[str] = mapped_column(String(120), nullable=False)


@dataclass(slots=True)
class BenchmarkJob(Job):
    key = "benchmark.job"

    async def handle(self, context: Any) -> None:
        context.container.resolve(BenchmarkState).count += 1


class BenchmarkState:
    def __init__(self) -> None:
        self.count = 0


async def _queue_benchmark(iterations: int) -> BenchmarkResult:
    config = QueueConfig(driver="memory", poll_interval=0.001, retry_delay=0)
    registry = JobRegistry()
    registry.register(BenchmarkJob)
    container = Container()
    container.instance(BenchmarkState, BenchmarkState())
    manager = QueueManager(config, InMemoryQueue(config), registry=registry, container=container)
    container.resolve(BenchmarkState)

    async def op() -> None:
        await manager.dispatch(BenchmarkJob())
        await manager.work(once=True)

    try:
        return await _measure_async("queue.memory", op, iterations=iterations)
    finally:
        await manager.close()


async def _database_benchmark(iterations: int) -> BenchmarkResult:
    from klyro_database import DatabaseManager

    with tempfile.TemporaryDirectory() as directory:
        manager = DatabaseManager.from_config(
            {"url": f"sqlite+aiosqlite:///{Path(directory) / 'bench.sqlite3'}"}
        )
        await manager.start()
        try:
            async with manager.engine().begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with manager.transaction() as session:
                await session.query(BenchmarkWidget).create(name="benchmark")

            async def op() -> None:
                async with manager.session() as session:
                    await session.query(BenchmarkWidget).get()

            return await _measure_async("database.sqlite", op, iterations=iterations)
        finally:
            await manager.close()


async def _template_benchmark(iterations: int) -> BenchmarkResult | None:
    try:
        from klyro_view import ViewConfig, ViewEngine
    except ImportError:
        return None
    with tempfile.TemporaryDirectory() as directory:
        views = Path(directory) / "resources" / "views"
        views.mkdir(parents=True)
        (views / "bench.html").write_text(
            "<h1>{{ title }}</h1><p>{{ value }}</p>", encoding="utf-8"
        )
        engine = ViewEngine(ViewConfig(base_path=directory))

        async def op() -> None:
            engine.render("bench.html", {"title": "Benchmark", "value": 1})

        return await _measure_async("template.render", op, iterations=iterations)


async def _run_async_benchmarks(iterations: int, include_optional: bool) -> list[BenchmarkResult]:
    results = [
        await _cache_benchmark(iterations),
        await _queue_benchmark(iterations),
        await _database_benchmark(max(5, iterations // 4)),
    ]
    if include_optional:
        template = await _template_benchmark(max(5, iterations // 2))
        if template is not None:
            results.append(template)
    return results


def run_benchmarks(
    *,
    iterations: int = 1000,
    include_optional: bool = True,
) -> dict[str, Any]:
    """Run deterministic, local benchmarks and return a machine-readable report."""
    if iterations < 1:
        raise ValueError("iterations must be at least 1")
    started = time.perf_counter()
    results: list[BenchmarkResult] = []
    results.extend(_router_benchmarks(iterations))
    results.extend(_dependency_benchmarks(iterations))
    results.extend(_application_benchmarks(iterations))
    results.extend(asyncio.run(_run_async_benchmarks(iterations, include_optional)))
    return {
        "version": 1,
        "environment": benchmark_environment(),
        "iterations": iterations,
        "duration_seconds": time.perf_counter() - started,
        "results": [result.to_dict() for result in results],
    }


def compare_results(
    current: dict[str, Any],
    baseline: dict[str, Any],
    *,
    threshold: float = 0.2,
) -> dict[str, Any]:
    """Compare operations/second and report regressions beyond a ratio threshold."""
    current_map = {item["name"]: item for item in current.get("results", [])}
    baseline_map = {item["name"]: item for item in baseline.get("results", [])}
    regressions: list[dict[str, Any]] = []
    improvements: list[dict[str, Any]] = []
    for name, base in baseline_map.items():
        candidate = current_map.get(name)
        if candidate is None or not base.get("operations_per_second"):
            continue
        ratio = candidate["operations_per_second"] / base["operations_per_second"]
        item = {"name": name, "ratio": round(ratio, 4)}
        if ratio < 1 - threshold:
            regressions.append(item)
        elif ratio > 1 + threshold:
            improvements.append(item)
    return {
        "threshold": threshold,
        "regressions": regressions,
        "improvements": improvements,
    }

from __future__ import annotations

import re
import time
import tracemalloc
from collections import Counter
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import event

from klyro import Application, NextHandler, Request, Response
from klyro_database import DatabaseManager
from klyro_testing.exceptions import ProfilingError

__all__ = [
    "JobProfile",
    "ProfileReport",
    "ProfilingMiddleware",
    "SQLQueryProfiler",
    "profile_job",
]

_LITERAL = re.compile(r"'(?:''|[^'])*'")
_NUMBER = re.compile(r"\b\d+\b")


def _normalize(statement: str) -> str:
    return _NUMBER.sub("?", _LITERAL.sub("?", statement.strip()))


@dataclass(frozen=True, slots=True)
class QueryTiming:
    statement: str
    duration_ms: float


class SQLQueryProfiler:
    """Collect SQL count, duration, slow queries, and repeated query patterns."""

    def __init__(self, *, slow_ms: float = 100, n_plus_one_threshold: int = 5) -> None:
        if slow_ms <= 0 or n_plus_one_threshold < 2:
            raise ProfilingError("Invalid SQL profiling thresholds")
        self.slow_ms = slow_ms
        self.n_plus_one_threshold = n_plus_one_threshold
        self._engines: list[Any] = []
        self._starts: dict[int, float] = {}
        self.queries: list[QueryTiming] = []

    def attach(self, manager: DatabaseManager) -> None:
        if self._engines:
            return
        for name in manager.connection_names:
            engine = manager.engine(name).sync_engine
            event.listen(engine, "before_cursor_execute", self._before)
            event.listen(engine, "after_cursor_execute", self._after)
            self._engines.append(engine)

    def reset(self) -> None:
        self.queries.clear()
        self._starts.clear()

    def detach(self) -> None:
        for engine in self._engines:
            event.remove(engine, "before_cursor_execute", self._before)
            event.remove(engine, "after_cursor_execute", self._after)
        self._engines.clear()
        self._starts.clear()

    def _before(
        self,
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        del conn, cursor, parameters, context, executemany
        self._starts[id(statement)] = time.perf_counter()

    def _after(
        self,
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        del conn, cursor, parameters, context, executemany
        started = self._starts.pop(id(statement), None)
        if started is None:
            return
        self.queries.append(
            QueryTiming(
                statement=_normalize(statement),
                duration_ms=(time.perf_counter() - started) * 1000,
            )
        )

    @property
    def count(self) -> int:
        return len(self.queries)

    @property
    def slow(self) -> tuple[QueryTiming, ...]:
        return tuple(query for query in self.queries if query.duration_ms >= self.slow_ms)

    @property
    def duplicates(self) -> tuple[tuple[str, int], ...]:
        counts = Counter(query.statement for query in self.queries)
        return tuple(
            sorted(
                (
                    (statement, count)
                    for statement, count in counts.items()
                    if count >= self.n_plus_one_threshold
                ),
                key=lambda item: (-item[1], item[0]),
            )
        )


@dataclass(frozen=True, slots=True)
class ProfileReport:
    method: str
    path: str
    route: str | None
    duration_ms: float
    query_count: int
    slow_queries: tuple[QueryTiming, ...] = ()
    duplicate_queries: tuple[tuple[str, int], ...] = ()
    memory_kb: float | None = None
    labels: Mapping[str, str] = field(default_factory=dict)

    @property
    def has_n_plus_one(self) -> bool:
        return bool(self.duplicate_queries)

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "path": self.path,
            "route": self.route,
            "duration_ms": round(self.duration_ms, 3),
            "query_count": self.query_count,
            "slow_queries": [
                {"statement": query.statement, "duration_ms": round(query.duration_ms, 3)}
                for query in self.slow_queries
            ],
            "duplicate_queries": [
                {"statement": statement, "count": count}
                for statement, count in self.duplicate_queries
            ],
            "memory_kb": None if self.memory_kb is None else round(self.memory_kb, 2),
        }


class ProfilingMiddleware:
    """Opt-in request profiling; disabled by default outside debug mode."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        database: DatabaseManager | None = None,
        metrics: Any = None,
        slow_ms: float = 100,
        n_plus_one_threshold: int = 5,
        memory: bool = False,
    ) -> None:
        self.enabled = enabled
        self.database = database
        self.metrics = metrics
        self.profiler = SQLQueryProfiler(
            slow_ms=slow_ms,
            n_plus_one_threshold=n_plus_one_threshold,
        )
        self.memory = memory

    @classmethod
    def from_app(
        cls,
        app: Application,
        *,
        database: DatabaseManager | None = None,
        metrics: Any = None,
        enabled: bool | None = None,
        **kwargs: Any,
    ) -> ProfilingMiddleware:
        return cls(
            enabled=app.debug if enabled is None else enabled,
            database=database,
            metrics=metrics,
            **kwargs,
        )

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        if not self.enabled:
            return await call_next(request)
        self.profiler.reset()
        if self.database is not None:
            self.profiler.attach(self.database)
        if self.memory and not tracemalloc.is_tracing():
            tracemalloc.start()
        if self.memory:
            tracemalloc.reset_peak()
        started = time.perf_counter()
        response: Response | None = None
        try:
            response = await call_next(request)
            return response
        finally:
            duration = (time.perf_counter() - started) * 1000
            memory_kb = None
            if self.memory:
                _current, peak = tracemalloc.get_traced_memory()
                memory_kb = peak / 1024
            if self.database is not None:
                self.profiler.detach()
            report = ProfileReport(
                method=request.method,
                path=request.path,
                route=request.state.get("route_name"),
                duration_ms=duration,
                query_count=self.profiler.count,
                slow_queries=self.profiler.slow,
                duplicate_queries=self.profiler.duplicates,
                memory_kb=memory_kb,
            )
            request.state["profile"] = report
            if response is not None:
                response.headers.set("Server-Timing", f"app;dur={duration:.1f}")
            self._record(report)

    def _record(self, report: ProfileReport) -> None:
        if self.metrics is None:
            return
        labels = {
            "method": report.method,
            "route": report.route or report.path,
        }
        try:
            self.metrics.observe("http.request.duration_ms", report.duration_ms, labels=labels)
            self.metrics.gauge("db.query.count", report.query_count, labels=labels)
            if report.slow_queries:
                self.metrics.increment("db.slow_queries", labels=labels)
            if report.duplicate_queries:
                self.metrics.increment("db.n_plus_one", labels=labels)
        except Exception:
            return


@dataclass(slots=True)
class JobProfile:
    name: str
    duration_ms: float = 0.0
    memory_kb: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "duration_ms": round(self.duration_ms, 3),
            "memory_kb": None if self.memory_kb is None else round(self.memory_kb, 2),
        }


@asynccontextmanager
async def profile_job(name: str, *, memory: bool = False) -> AsyncIterator[JobProfile]:
    """Time a background job body; the yielded profile is final after exit."""
    if memory and not tracemalloc.is_tracing():
        tracemalloc.start()
    if memory:
        tracemalloc.reset_peak()
    started = time.perf_counter()
    report = JobProfile(name=name)
    try:
        yield report
    finally:
        report.duration_ms = (time.perf_counter() - started) * 1000
        if memory:
            _current, peak = tracemalloc.get_traced_memory()
            report.memory_kb = peak / 1024

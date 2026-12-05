from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from klyro import Application, ServiceProvider
from klyro_infrastructure.cache import CacheManager
from klyro_infrastructure.config import (
    CacheConfig,
    ObservabilityConfig,
    SchedulerConfig,
    StorageConfig,
)
from klyro_infrastructure.events import EventDispatcher, QueuedListenerJob
from klyro_infrastructure.exceptions import InfrastructureError
from klyro_infrastructure.observability import (
    DatabasePoolMetrics,
    ErrorReporter,
    HealthRegistry,
    InMemoryMetrics,
    LoggingErrorReporter,
    Metrics,
    NoopMetrics,
    NullTracer,
    ObservabilityMiddleware,
    OpenTelemetryTracer,
    Tracer,
)
from klyro_infrastructure.queue import JobRegistry, QueueManager
from klyro_infrastructure.scheduler import ScheduleRegistry, SchedulerRunner, build_lock
from klyro_infrastructure.storage import StorageManager

logger = logging.getLogger("klyro.infrastructure")

__all__ = ["InfrastructureServiceProvider"]


class InfrastructureServiceProvider(ServiceProvider):
    """Register and lifecycle-manage reusable Klyro infrastructure services."""

    def __init__(self, app: Application) -> None:
        super().__init__(app)
        self.observability_config = ObservabilityConfig.from_config(app.config)
        self.cache = CacheManager(CacheConfig.from_config(app.config))
        self.storage = StorageManager(StorageConfig.from_config(app.config))
        self.jobs = JobRegistry()
        self.jobs.register(QueuedListenerJob)
        self.queue = QueueManager.from_config(
            app.config,
            registry=self.jobs,
            container=app.container,
        )
        self.events = EventDispatcher(queue=self.queue)
        self.schedules = ScheduleRegistry()
        scheduler_config = SchedulerConfig.from_config(app.config)
        self.metrics: Metrics = (
            InMemoryMetrics() if self.observability_config.metrics_enabled else NoopMetrics()
        )
        self.health = HealthRegistry()
        self.tracer = self._build_tracer()
        self.error_reporter: ErrorReporter = LoggingErrorReporter()
        self.scheduler = SchedulerRunner(
            self.schedules,
            config=scheduler_config,
            lock=build_lock(scheduler_config),
            metrics=self.metrics,
        )

    def _build_tracer(self) -> Tracer:
        if not self.observability_config.tracing_enabled:
            return NullTracer()
        return OpenTelemetryTracer(service_name=self.observability_config.service_name)

    def register(self) -> None:
        self.app.container.instance(CacheManager, self.cache)
        self.app.container.instance(StorageManager, self.storage)
        self.app.container.instance(JobRegistry, self.jobs)
        self.app.container.instance(QueueManager, self.queue)
        self.app.container.instance(EventDispatcher, self.events)
        self.app.container.instance(ScheduleRegistry, self.schedules)
        self.app.container.instance(SchedulerRunner, self.scheduler)
        self.app.container.instance(Metrics, self.metrics)
        self.app.container.instance(HealthRegistry, self.health)
        self.app.container.instance(Tracer, self.tracer)
        self.app.container.instance(ErrorReporter, self.error_reporter)
        if self.observability_config.request_middleware:
            self.app.add_middleware(
                ObservabilityMiddleware(
                    metrics=self.metrics,
                    tracer=self.tracer,
                    error_reporter=self.error_reporter,
                )
            )
        self._register_health_checks()
        self.app.on_shutdown(self._shutdown)

    def _register_health_checks(self) -> None:
        async def cache_health() -> bool:
            return all((await self.cache.health()).values())

        async def storage_health() -> bool:
            return all((await self.storage.health()).values())

        async def queue_health() -> bool:
            await self.queue.size()
            return True

        self.health.register("cache", cache_health)
        self.health.register("storage", storage_health)
        self.health.register("queue", queue_health)
        try:
            from klyro_database import DatabaseManager
        except ImportError:
            return
        if not self.app.container.has(DatabaseManager):
            return

        async def database_health() -> bool:
            manager = self.app.container.resolve(DatabaseManager)
            results = await manager.health_check_all()
            return all(result.healthy for result in results)

        self.health.register("database", database_health)

    async def boot(self) -> None:
        await self.cache.start()
        await self.storage.start()
        await self.queue.start()
        if self.observability_config.health_on_startup:
            report = await self.health.check()
            if not report.healthy:
                failed = ", ".join(result.name for result in report.results if not result.healthy)
                raise InfrastructureError(f"Infrastructure health check failed: {failed}")
        try:
            from klyro_database import DatabaseManager
        except ImportError:
            return
        if self.app.container.has(DatabaseManager):
            DatabasePoolMetrics.collect(
                self.app.container.resolve(DatabaseManager),
                self.metrics,
            )

    async def _shutdown(self) -> None:
        errors: list[BaseException] = []
        self.scheduler.shutdown()
        for name, closer in (
            ("queue", self.queue.close),
            ("storage", self.storage.close),
            ("cache", self.cache.close),
        ):
            try:
                await closer()
            except Exception as exc:
                logger.error("Infrastructure cleanup failed for %s", name)
                errors.append(exc)
        if errors:
            raise InfrastructureError(f"Infrastructure cleanup failed for {len(errors)} service(s)")

    def diagnostics(self) -> Mapping[str, Any]:
        return {
            "cache": {
                "default": self.cache.config.default,
                "stores": {name: store.driver for name, store in self.cache.config.stores.items()},
            },
            "queue": {
                "driver": self.queue.config.driver,
                "queue": self.queue.config.queue,
            },
            "storage": {
                "default": self.storage.config.default,
                "disks": {name: disk.driver for name, disk in self.storage.config.disks.items()},
            },
            "scheduler": {
                "timezone": self.scheduler.config.timezone,
                "lock": self.scheduler.config.lock_driver,
                "tasks": [task.name for task in self.schedules.tasks],
            },
            "observability": {
                "metrics": self.observability_config.metrics_enabled,
                "tracing": self.observability_config.tracing_enabled,
                "json_logging": self.observability_config.json_logging,
            },
        }

    def __repr__(self) -> str:
        return (
            f"InfrastructureServiceProvider(cache={self.cache.config.default!r}, "
            f"queue={self.queue.config.driver!r}, "
            f"storage={self.storage.config.default!r})"
        )

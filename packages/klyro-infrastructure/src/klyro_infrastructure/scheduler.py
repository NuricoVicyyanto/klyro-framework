from __future__ import annotations

import asyncio
import inspect
import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.base import BaseTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from klyro_infrastructure.config import SchedulerConfig
from klyro_infrastructure.exceptions import SchedulerError

__all__ = [
    "InMemoryLock",
    "Lock",
    "RedisLock",
    "ScheduleRegistry",
    "ScheduledTask",
    "SchedulerRunner",
]

logger = logging.getLogger("klyro.scheduler")
TaskCallable = Callable[[], Any | Awaitable[Any]]


class Lock(ABC):
    """Distributed lock contract for schedule overlap prevention."""

    @abstractmethod
    def acquire(self, name: str, *, timeout: float = 0) -> Any: ...

    @abstractmethod
    async def close(self) -> None: ...


class InMemoryLock(Lock):
    """Process-local non-blocking lock suitable for one scheduler instance."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._guard = asyncio.Lock()

    async def _lock(self, name: str) -> asyncio.Lock:
        async with self._guard:
            return self._locks.setdefault(name, asyncio.Lock())

    @asynccontextmanager
    async def acquire(self, name: str, *, timeout: float = 0) -> AsyncIterator[bool]:  # noqa: ASYNC109
        lock = await self._lock(name)
        try:
            await asyncio.wait_for(lock.acquire(), timeout=max(0.001, timeout))
        except TimeoutError:
            yield False
            return
        try:
            yield True
        finally:
            lock.release()

    async def close(self) -> None:
        self._locks.clear()


class RedisLock(Lock):
    """Redis SET NX/PX lock for multiple scheduler instances.

    Live certification requires a configured Redis service.
    """

    def __init__(self, url: str, *, ttl: float) -> None:
        self._url = url
        self._ttl_ms = max(1, int(ttl * 1000))
        self._client: Any = None

    async def _redis(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import redis.asyncio as redis
        except ImportError as exc:
            raise SchedulerError("Install klyro-infrastructure[redis] for Redis locks") from exc
        self._client = redis.from_url(self._url, decode_responses=True)  # type: ignore[no-untyped-call]
        return self._client

    @asynccontextmanager
    async def acquire(self, name: str, *, timeout: float = 0) -> AsyncIterator[bool]:  # noqa: ASYNC109
        del timeout
        client = await self._redis()
        key = f"klyro:scheduler:lock:{name}"
        token = uuid4().hex
        acquired = bool(await client.set(key, token, nx=True, px=self._ttl_ms))
        try:
            yield acquired
        finally:
            if acquired:
                script = """
                if redis.call('GET', KEYS[1]) == ARGV[1] then
                  return redis.call('DEL', KEYS[1])
                end
                return 0
                """
                await client.eval(script, 1, key, token)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


def build_lock(config: SchedulerConfig) -> Lock:
    if config.lock_driver == "redis":
        if not config.redis_url:
            raise SchedulerError("Redis scheduler lock requires scheduler.redis_url")
        return RedisLock(config.redis_url, ttl=config.lock_timeout)
    return InMemoryLock()


@dataclass(frozen=True, slots=True)
class ScheduledTask:
    name: str
    task: TaskCallable
    trigger: BaseTrigger
    timeout: float | None = None

    def next_run(self, after: datetime | None = None) -> datetime | None:
        now = after or datetime.now(UTC)
        return cast(datetime | None, self.trigger.get_next_fire_time(None, now))


class ScheduleRegistry:
    """Instance-local schedule definitions with named, duplicate-safe tasks."""

    def __init__(self) -> None:
        self._tasks: dict[str, ScheduledTask] = {}

    def add(
        self,
        name: str,
        task: TaskCallable,
        trigger: BaseTrigger,
        *,
        timeout: float | None = None,
    ) -> None:
        if not name or not isinstance(name, str):
            raise SchedulerError("Schedule names must be non-empty strings")
        if name in self._tasks:
            raise SchedulerError(f"Schedule is already registered: {name!r}")
        if not callable(task):
            raise SchedulerError("Scheduled tasks must be callable")
        self._tasks[name] = ScheduledTask(name=name, task=task, trigger=trigger, timeout=timeout)

    def interval(
        self,
        name: str,
        task: TaskCallable,
        *,
        seconds: int = 0,
        minutes: int = 0,
        hours: int = 0,
        timeout: float | None = None,
    ) -> None:
        if not any((seconds, minutes, hours)):
            raise SchedulerError("Interval schedules require a positive interval")
        self.add(
            name,
            task,
            IntervalTrigger(seconds=seconds, minutes=minutes, hours=hours),
            timeout=timeout,
        )

    def daily(
        self,
        name: str,
        task: TaskCallable,
        *,
        hour: int = 0,
        minute: int = 0,
        timezone: str = "UTC",
        timeout: float | None = None,
    ) -> None:
        tz = _zone(timezone)
        self.add(name, task, CronTrigger(hour=hour, minute=minute, timezone=tz), timeout=timeout)

    def weekly(
        self,
        name: str,
        task: TaskCallable,
        *,
        day_of_week: str = "mon",
        hour: int = 0,
        minute: int = 0,
        timezone: str = "UTC",
        timeout: float | None = None,
    ) -> None:
        tz = _zone(timezone)
        self.add(
            name,
            task,
            CronTrigger(day_of_week=day_of_week, hour=hour, minute=minute, timezone=tz),
            timeout=timeout,
        )

    def monthly(
        self,
        name: str,
        task: TaskCallable,
        *,
        day: int = 1,
        hour: int = 0,
        minute: int = 0,
        timezone: str = "UTC",
        timeout: float | None = None,
    ) -> None:
        tz = _zone(timezone)
        self.add(
            name,
            task,
            CronTrigger(day=day, hour=hour, minute=minute, timezone=tz),
            timeout=timeout,
        )

    @property
    def tasks(self) -> tuple[ScheduledTask, ...]:
        return tuple(self._tasks.values())

    def get(self, name: str) -> ScheduledTask:
        try:
            return self._tasks[name]
        except KeyError as exc:
            raise SchedulerError(f"Unknown schedule: {name!r}") from exc

    def __len__(self) -> int:
        return len(self._tasks)


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise SchedulerError(f"Unknown timezone: {name!r}") from exc


class SchedulerRunner:
    """Run a schedule registry with overlap and failure protection."""

    def __init__(
        self,
        registry: ScheduleRegistry,
        *,
        config: SchedulerConfig | None = None,
        lock: Lock | None = None,
        metrics: Any = None,
        error_handler: Callable[[str, Exception], Any] | None = None,
    ) -> None:
        self.registry = registry
        self.config = config or SchedulerConfig()
        self.lock = lock or build_lock(self.config)
        self.metrics = metrics
        self.error_handler = error_handler
        self._scheduler: AsyncIOScheduler | None = None

    async def _run_task(self, task: ScheduledTask) -> bool:
        async with self.lock.acquire(task.name, timeout=0) as acquired:
            if not acquired:
                logger.warning(
                    "Scheduler task skipped because it is already running: %s", task.name
                )
                self._metric(task.name, "skipped")
                return False
            try:
                if task.timeout is not None:
                    await asyncio.wait_for(self._invoke(task.task), timeout=task.timeout)
                else:
                    await self._invoke(task.task)
            except Exception as exc:
                logger.error(
                    "Scheduler task failed: %s (%s)",
                    task.name,
                    type(exc).__name__,
                )
                self._metric(task.name, "failed")
                if self.error_handler is not None:
                    result = self.error_handler(task.name, exc)
                    if inspect.isawaitable(result):
                        await result
                return False
            self._metric(task.name, "success")
            return True

    async def _invoke(self, task: TaskCallable) -> Any:
        if inspect.iscoroutinefunction(task):
            return await task()
        result = await asyncio.to_thread(task)
        if inspect.isawaitable(result):
            return await result
        return result

    async def trigger(self, name: str) -> bool:
        return await self._run_task(self.registry.get(name))

    def next_runs(self) -> tuple[tuple[str, datetime | None], ...]:
        return tuple((task.name, task.next_run()) for task in self.registry.tasks)

    async def serve(self, *, stop_event: asyncio.Event | None = None) -> None:
        timezone = _zone(self.config.timezone)
        scheduler = AsyncIOScheduler(timezone=timezone)
        for task in self.registry.tasks:
            scheduler.add_job(
                self._run_task,
                trigger=task.trigger,
                args=[task],
                id=task.name,
                name=task.name,
                max_instances=1,
                coalesce=True,
                misfire_grace_time=30,
                replace_existing=False,
            )
        self._scheduler = scheduler
        scheduler.start()
        logger.info("Scheduler started with %d task(s)", len(self.registry.tasks))
        try:
            if stop_event is None:
                await asyncio.Event().wait()
            else:
                await stop_event.wait()
        finally:
            scheduler.shutdown(wait=False)
            self._scheduler = None
            await self.lock.close()

    def shutdown(self) -> None:
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None

    def _metric(self, task: str, status: str) -> None:
        if self.metrics is None:
            return
        try:
            self.metrics.increment(
                "scheduler.runs",
                labels={"task": task, "status": status},
            )
        except Exception:
            logger.exception("Scheduler metric recording failed")

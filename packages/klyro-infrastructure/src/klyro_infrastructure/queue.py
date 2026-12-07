from __future__ import annotations

import asyncio
import json
import random
import time
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar, TypeVar, cast
from uuid import uuid4

from klyro import Config, Container
from klyro_infrastructure.config import QueueConfig
from klyro_infrastructure.exceptions import (
    JobError,
    JobNotFoundError,
    JobTimeoutError,
    QueueError,
)

TJob = TypeVar("TJob", bound="Job")


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise JobError("Job payloads must be JSON serializable") from exc


@dataclass(slots=True)
class JobContext:
    """Worker context passed to jobs. It never contains request objects."""

    container: Container
    manager: QueueManager
    job_id: str
    attempt: int


class Job:
    """Base class for serializable background jobs."""

    key: ClassVar[str | None] = None
    max_attempts: ClassVar[int | None] = None
    timeout: ClassVar[float | None] = None
    queue: ClassVar[str | None] = None
    idempotency_key: ClassVar[str | None] = None

    async def handle(self, context: JobContext) -> Any:
        raise NotImplementedError("Job subclasses must implement handle()")

    def payload(self) -> dict[str, Any]:
        try:
            return asdict(cast(Any, self))
        except TypeError as exc:
            raise JobError("Job payloads require a dataclass or a payload() override") from exc

    @classmethod
    def from_payload(cls: type[TJob], payload: Mapping[str, Any]) -> TJob:
        try:
            return cls(**dict(payload))
        except TypeError as exc:
            raise JobError(f"Invalid payload for job {cls.__name__}") from exc

    @classmethod
    def default_key(cls) -> str:
        return cls.key or f"{cls.__module__}.{cls.__qualname__}"


class JobRegistry:
    """Explicit, duplicate-safe registry of worker-approved job classes."""

    def __init__(self) -> None:
        self._jobs: dict[str, type[Job]] = {}

    def register(self, job_type: type[Job], *, key: str | None = None) -> str:
        if not isinstance(job_type, type) or not issubclass(job_type, Job):
            raise JobError("Only Job subclasses can be registered")
        resolved = key or job_type.default_key()
        if not resolved:
            raise JobError("Job keys must be non-empty")
        existing = self._jobs.get(resolved)
        if existing is not None and existing is not job_type:
            raise JobError(f"Job key {resolved!r} is already registered")
        self._jobs[resolved] = job_type
        return resolved

    def resolve(self, key: str) -> type[Job]:
        try:
            return self._jobs[key]
        except KeyError as exc:
            raise JobError(f"Job is not registered: {key!r}") from exc

    def key_for(self, job_type: type[Job]) -> str:
        for key, registered in self._jobs.items():
            if registered is job_type:
                return key
        raise JobError(f"Job class is not registered: {job_type.__name__}")

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._jobs))

    def __len__(self) -> int:
        return len(self._jobs)


@dataclass(slots=True)
class JobEnvelope:
    id: str
    job_key: str
    payload: dict[str, Any]
    queue: str
    attempts: int
    max_attempts: int
    timeout: float
    available_at: float
    idempotency_key: str | None = None
    created_at: datetime = field(default_factory=_utcnow)


@dataclass(frozen=True, slots=True)
class FailedJob:
    id: str
    job_key: str
    payload: Mapping[str, Any]
    queue: str
    attempts: int
    error: str
    failed_at: datetime


class JobExecutor:
    __slots__ = ("_manager",)

    def __init__(self, manager: QueueManager) -> None:
        self._manager = manager

    async def execute(self, envelope: JobEnvelope) -> Any:
        job_type = self._manager.registry.resolve(envelope.job_key)
        job = job_type.from_payload(envelope.payload)
        context = JobContext(
            container=self._manager.container,
            manager=self._manager,
            job_id=envelope.id,
            attempt=envelope.attempts,
        )
        try:
            return await asyncio.wait_for(job.handle(context), timeout=envelope.timeout)
        except TimeoutError as exc:
            raise JobTimeoutError(
                f"Job {envelope.job_key!r} exceeded its {envelope.timeout:g}s timeout"
            ) from exc


class QueueBackend(ABC):
    """High-level queue/worker backend contract."""

    @abstractmethod
    async def enqueue(self, envelope: JobEnvelope) -> str: ...

    @abstractmethod
    async def run(
        self,
        executor: JobExecutor,
        *,
        once: bool = False,
        stop_event: asyncio.Event | None = None,
    ) -> None: ...

    @abstractmethod
    async def failed(self) -> tuple[FailedJob, ...]: ...

    @abstractmethod
    async def retry_failed(self, job_id: str) -> str: ...

    @abstractmethod
    async def flush_failed(self) -> int: ...

    @abstractmethod
    async def size(self) -> int: ...

    @abstractmethod
    async def close(self) -> None: ...


class InMemoryQueue(QueueBackend):
    """Async in-process queue with delays, retries, timeouts, and failed jobs."""

    def __init__(self, config: QueueConfig) -> None:
        self.config = config
        self._ready: deque[JobEnvelope] = deque()
        self._delayed: list[tuple[float, JobEnvelope]] = []
        self._failed: dict[str, FailedJob] = {}
        self._idempotency: dict[str, tuple[str, float]] = {}
        self._condition = asyncio.Condition()
        self._closed = False

    async def enqueue(self, envelope: JobEnvelope) -> str:
        if self._closed:
            raise QueueError("Queue backend is closed")
        _json(envelope.payload)
        now = time.time()
        async with self._condition:
            if envelope.idempotency_key:
                existing = self._idempotency.get(envelope.idempotency_key)
                if existing is not None and existing[1] > now:
                    return existing[0]
                if len(self._idempotency) >= 1024:
                    self._idempotency = {
                        key: value for key, value in self._idempotency.items() if value[1] > now
                    }
            if (
                self.config.max_queue_size is not None
                and len(self._ready) + len(self._delayed) >= self.config.max_queue_size
            ):
                raise QueueError(
                    f"Queue {self.config.queue!r} is full "
                    f"(max_queue_size={self.config.max_queue_size})"
                )
            if envelope.idempotency_key:
                self._idempotency[envelope.idempotency_key] = (
                    envelope.id,
                    now + self.config.idempotency_ttl,
                )
            if envelope.available_at > now:
                self._delayed.append((envelope.available_at, envelope))
            else:
                self._ready.append(envelope)
            self._condition.notify_all()
        return envelope.id

    def _retry_delay(self, attempt: int) -> float:
        delay = self.config.retry_delay
        if self.config.retry_backoff:
            delay *= 2 ** max(0, attempt - 1)
        delay = min(delay, self.config.retry_max_delay)
        if self.config.retry_jitter and delay > 0:
            delay += random.uniform(0, delay * self.config.retry_jitter)  # nosec B311
        return max(0.0, delay)

    async def _execute(self, executor: JobExecutor, envelope: JobEnvelope) -> None:
        envelope.attempts += 1
        try:
            await executor.execute(envelope)
        except Exception as exc:
            if envelope.attempts < envelope.max_attempts:
                envelope.available_at = time.time() + self._retry_delay(envelope.attempts)
                async with self._condition:
                    self._delayed.append((envelope.available_at, envelope))
                    self._condition.notify_all()
            else:
                self._failed[envelope.id] = FailedJob(
                    id=envelope.id,
                    job_key=envelope.job_key,
                    payload=dict(envelope.payload),
                    queue=envelope.queue,
                    attempts=envelope.attempts,
                    error=f"{type(exc).__name__}: {exc}",
                    failed_at=_utcnow(),
                )

    async def _worker(
        self,
        executor: JobExecutor,
        stop_event: asyncio.Event | None,
    ) -> None:
        while not self._closed and not (stop_event and stop_event.is_set()):
            envelope = await self._reserve(self.config.poll_interval)
            if envelope is None:
                continue
            await self._execute(executor, envelope)

    def _move_delayed(self) -> None:
        now = time.time()
        due = [item for item in self._delayed if item[0] <= now]
        if not due:
            return
        self._delayed = [item for item in self._delayed if item[0] > now]
        self._ready.extend(envelope for _, envelope in sorted(due, key=lambda item: item[0]))

    async def _reserve(self, timeout: float) -> JobEnvelope | None:  # noqa: ASYNC109
        async with self._condition:
            while True:
                if self._closed:
                    return None
                self._move_delayed()
                if self._ready:
                    return self._ready.popleft()
                wait_for = timeout
                if self._delayed:
                    next_due = min(item[0] for item in self._delayed)
                    wait_for = min(wait_for, max(0.0, next_due - time.time()))
                try:
                    await asyncio.wait_for(self._condition.wait(), timeout=wait_for)
                except TimeoutError:
                    return None

    async def run(
        self,
        executor: JobExecutor,
        *,
        once: bool = False,
        stop_event: asyncio.Event | None = None,
    ) -> None:
        if once:
            envelope = await self._reserve(self.config.poll_interval)
            if envelope is not None:
                await self._execute(executor, envelope)
            return
        workers = [
            asyncio.create_task(self._worker(executor, stop_event))
            for _ in range(self.config.worker_concurrency)
        ]
        try:
            await asyncio.gather(*workers)
        except asyncio.CancelledError:
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
            raise

    async def failed(self) -> tuple[FailedJob, ...]:
        return tuple(sorted(self._failed.values(), key=lambda job: job.failed_at, reverse=True))

    async def retry_failed(self, job_id: str) -> str:
        failed = self._failed.pop(job_id, None)
        if failed is None:
            raise JobNotFoundError(f"Failed job not found: {job_id}")
        envelope = JobEnvelope(
            id=failed.id,
            job_key=failed.job_key,
            payload=dict(failed.payload),
            queue=failed.queue,
            attempts=0,
            max_attempts=self.config.max_attempts,
            timeout=self.config.job_timeout,
            available_at=time.time(),
            idempotency_key=None,
        )
        await self.enqueue(envelope)
        return envelope.id

    async def flush_failed(self) -> int:
        count = len(self._failed)
        self._failed.clear()
        return count

    async def size(self) -> int:
        async with self._condition:
            self._move_delayed()
            return len(self._ready) + len(self._delayed)

    async def close(self) -> None:
        async with self._condition:
            self._closed = True
            self._idempotency.clear()
            self._condition.notify_all()


def _json_serializer(value: dict[str, Any]) -> bytes:
    return _json(value).encode("utf-8")


def _json_deserializer(value: bytes) -> dict[str, Any]:
    try:
        decoded = json.loads(value)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise QueueError("Redis queue payload is not valid JSON") from exc
    if not isinstance(decoded, dict):
        raise QueueError("Redis queue payload must be an object")
    return decoded


class RedisQueue(QueueBackend):
    """Redis queue adapter built on arq and JSON serialization.

    The Redis path is optional and live certification requires
    ``KLYRO_TEST_REDIS_URL`` integration tests.
    """

    def __init__(self, config: QueueConfig) -> None:
        if not config.url:
            raise QueueError("Redis queue requires queue.url")
        self.config = config
        self._pool: Any = None
        self._failed_key = f"klyro:queue:failed:{config.queue}"
        self._closed = False

    async def start(self) -> None:
        if self._pool is not None:
            return
        try:
            from arq import create_pool
            from arq.connections import RedisSettings
        except ImportError as exc:
            raise QueueError("Install klyro-infrastructure[queue] to use Redis queue") from exc
        try:
            self._pool = await create_pool(
                RedisSettings.from_dsn(self.config.url or ""),
                job_serializer=_json_serializer,
                job_deserializer=_json_deserializer,
                default_queue_name=self.config.queue,
            )
        except Exception as exc:
            raise QueueError(f"Could not connect to Redis queue: {type(exc).__name__}") from exc

    async def enqueue(self, envelope: JobEnvelope) -> str:
        await self.start()
        delay = max(0.0, envelope.available_at - time.time())
        idempotency_key: str | None = None
        if envelope.idempotency_key:
            idempotency_key = f"klyro:queue:idempotency:{envelope.idempotency_key}"
            existing = await self._pool.get(idempotency_key)
            if existing:
                return str(existing)
        if self.config.max_queue_size is not None:
            try:
                pending = int(await self._pool.zcard(envelope.queue))
            except Exception as exc:
                raise QueueError(f"Redis queue size check failed: {type(exc).__name__}") from exc
            if pending >= self.config.max_queue_size:
                raise QueueError(
                    f"Queue {envelope.queue!r} is full "
                    f"(max_queue_size={self.config.max_queue_size})"
                )
        if idempotency_key is not None:
            acquired = await self._pool.set(
                idempotency_key,
                envelope.id,
                nx=True,
                ex=max(1, int(self.config.idempotency_ttl)),
            )
            if not acquired:
                existing = await self._pool.get(idempotency_key)
                return str(existing or envelope.id)
        try:
            job = await self._pool.enqueue_job(
                "klyro_job",
                envelope.job_key,
                envelope.payload,
                envelope.max_attempts,
                envelope.timeout,
                envelope.queue,
                _job_id=envelope.id,
                _queue_name=envelope.queue,
                _defer_by=delay or None,
            )
        except Exception as exc:
            raise QueueError(f"Redis queue enqueue failed: {type(exc).__name__}") from exc
        if job is None:
            raise QueueError("Redis queue rejected duplicate job id")
        return str(job.job_id)

    async def run(
        self,
        executor: JobExecutor,
        *,
        once: bool = False,
        stop_event: asyncio.Event | None = None,
    ) -> None:
        await self.start()
        try:
            from arq.worker import Worker
            from arq.worker import func as worker_func
        except ImportError as exc:
            raise QueueError("Install klyro-infrastructure[queue] to use Redis queue") from exc

        queue = self
        failed_key = self._failed_key

        async def execute(
            context: dict[str, Any],
            job_key: str,
            payload: dict[str, Any],
            max_attempts: int,
            timeout: float,  # noqa: ASYNC109
            queue_name: str,
        ) -> None:
            job_id = str(context.get("job_id", ""))
            attempt = int(context.get("job_try", 1))
            envelope = JobEnvelope(
                id=job_id,
                job_key=job_key,
                payload=payload,
                queue=queue_name,
                attempts=attempt,
                max_attempts=max_attempts,
                timeout=timeout,
                available_at=time.time(),
            )
            try:
                await executor.execute(envelope)
            except Exception as exc:
                if attempt >= max_attempts:
                    failed = FailedJob(
                        id=job_id,
                        job_key=job_key,
                        payload=payload,
                        queue=queue_name,
                        attempts=attempt,
                        error=f"{type(exc).__name__}: {exc}",
                        failed_at=_utcnow(),
                    )
                    client = await queue._redis()
                    await client.hset(
                        failed_key,
                        job_id,
                        _json(
                            {
                                "id": failed.id,
                                "job_key": failed.job_key,
                                "payload": failed.payload,
                                "queue": failed.queue,
                                "attempts": failed.attempts,
                                "error": failed.error,
                                "failed_at": failed.failed_at.isoformat(),
                            }
                        ),
                    )
                    return None
                raise
            client = await queue._redis()
            await client.hdel(failed_key, job_id)
            return None

        worker = Worker(
            functions=[
                worker_func(
                    cast(Any, execute),
                    name="klyro_job",
                    max_tries=1000,
                    keep_result=0,
                )
            ],
            queue_name=self.config.queue,
            redis_pool=self._pool,
            burst=once,
            handle_signals=False,
            keep_result=0,
            max_tries=1000,
            job_timeout=86400,
            max_jobs=self.config.worker_concurrency,
            poll_delay=self.config.poll_interval,
            job_serializer=_json_serializer,
            job_deserializer=_json_deserializer,
            ctx={"queue": self, "redis": self._pool, "failed_key": failed_key},
        )
        if stop_event is None:
            await worker.async_run()
            return
        task = asyncio.create_task(worker.async_run())
        stop_task = asyncio.create_task(stop_event.wait())
        _done, pending = await asyncio.wait({task, stop_task}, return_when=asyncio.FIRST_COMPLETED)
        for item in pending:
            item.cancel()
        if stop_event.is_set():
            await worker.close()
            await task
        else:
            stop_task.cancel()
            await task

    async def _redis(self) -> Any:
        await self.start()
        return self._pool

    async def failed(self) -> tuple[FailedJob, ...]:
        client = await self._redis()
        try:
            raw = await client.hgetall(self._failed_key)
        except Exception as exc:
            raise QueueError(f"Redis failed-job lookup failed: {type(exc).__name__}") from exc
        jobs: list[FailedJob] = []
        for value in raw.values():
            try:
                data = json.loads(value)
                jobs.append(
                    FailedJob(
                        id=str(data["id"]),
                        job_key=str(data["job_key"]),
                        payload=dict(data["payload"]),
                        queue=str(data["queue"]),
                        attempts=int(data["attempts"]),
                        error=str(data["error"]),
                        failed_at=datetime.fromisoformat(str(data["failed_at"])),
                    )
                )
            except Exception:  # nosec B112
                # Skip malformed records instead of hiding healthy failures.
                continue
        return tuple(sorted(jobs, key=lambda job: job.failed_at, reverse=True))

    async def retry_failed(self, job_id: str) -> str:
        jobs = {job.id: job for job in await self.failed()}
        failed = jobs.get(job_id)
        if failed is None:
            raise JobNotFoundError(f"Failed job not found: {job_id}")
        envelope = JobEnvelope(
            id=uuid4().hex,
            job_key=failed.job_key,
            payload=dict(failed.payload),
            queue=failed.queue,
            attempts=0,
            max_attempts=self.config.max_attempts,
            timeout=self.config.job_timeout,
            available_at=time.time(),
        )
        new_id = await self.enqueue(envelope)
        await (await self._redis()).hdel(self._failed_key, job_id)
        return new_id

    async def flush_failed(self) -> int:
        client = await self._redis()
        count = int(await client.hlen(self._failed_key))
        await client.delete(self._failed_key)
        return count

    async def size(self) -> int:
        await self.start()
        try:
            return int(await self._pool.zcard(self.config.queue))
        except Exception as exc:
            raise QueueError(f"Redis queue size failed: {type(exc).__name__}") from exc

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None


class QueueManager:
    """Own a queue backend, job registry, failed-job operations, and worker."""

    def __init__(
        self,
        config: QueueConfig,
        backend: QueueBackend,
        *,
        registry: JobRegistry,
        container: Container,
    ) -> None:
        self.config = config
        self.backend = backend
        self.registry = registry
        self.container = container
        self._closed = False

    @classmethod
    def from_config(
        cls,
        config: Config,
        *,
        registry: JobRegistry,
        container: Container,
    ) -> QueueManager:
        settings = QueueConfig.from_config(config)
        backend: QueueBackend = (
            RedisQueue(settings) if settings.driver == "redis" else InMemoryQueue(settings)
        )
        return cls(settings, backend, registry=registry, container=container)

    async def dispatch(
        self,
        job: Job,
        *,
        delay: float = 0,
        idempotency_key: str | None = None,
    ) -> str:
        if self._closed:
            raise QueueError("Queue manager is closed")
        if delay < 0:
            raise QueueError("Job delay cannot be negative")
        key = self.registry.key_for(type(job))
        payload = job.payload()
        _json(payload)
        queue_name = job.queue or self.config.queue
        envelope = JobEnvelope(
            id=uuid4().hex,
            job_key=key,
            payload=payload,
            queue=queue_name,
            attempts=0,
            max_attempts=job.max_attempts or self.config.max_attempts,
            timeout=job.timeout or self.config.job_timeout,
            available_at=time.time() + delay,
            idempotency_key=idempotency_key or job.idempotency_key,
        )
        return await self.backend.enqueue(envelope)

    async def work(
        self,
        *,
        once: bool = False,
        stop_event: asyncio.Event | None = None,
    ) -> None:
        await self.backend.run(JobExecutor(self), once=once, stop_event=stop_event)

    async def start(self) -> None:
        start = getattr(self.backend, "start", None)
        if start is not None:
            await start()

    async def failed(self) -> tuple[FailedJob, ...]:
        return await self.backend.failed()

    async def retry_failed(self, job_id: str) -> str:
        return await self.backend.retry_failed(job_id)

    async def flush_failed(self) -> int:
        return await self.backend.flush_failed()

    async def size(self) -> int:
        return await self.backend.size()

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self.backend.close()

    def __repr__(self) -> str:
        return f"QueueManager(queue={self.config.queue!r}, driver={self.config.driver!r})"

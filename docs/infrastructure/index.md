# Infrastructure

`klyro-infrastructure` provides application-level infrastructure without adding
those concerns to the `klyro-core` kernel. It is async-first, configured through
normal namespaced config modules, and registered with
`InfrastructureServiceProvider`.

```bash
pip install "klyro-infrastructure[redis,queue,s3,otel]"
```

The generated project already depends on the base package. Optional extras are
needed only for Redis, arq/S3, or OpenTelemetry.

## Services and lifecycles

`InfrastructureServiceProvider` creates one instance per application and
registers these services in the container:

| Service | Purpose |
| --- | --- |
| `CacheManager` | Named cache stores |
| `QueueManager` | Dispatch, workers, failed jobs |
| `EventDispatcher` | Listener registration and dispatch |
| `StorageManager` | Named local/S3 disks |
| `ScheduleRegistry` | Schedule definitions |
| `SchedulerRunner` | APScheduler runtime and locking |
| `Metrics` | Counters, gauges, histograms |
| `HealthRegistry` | Readiness/liveness callbacks |
| `Tracer` | No-op or OpenTelemetry tracer |
| `ErrorReporter` | Application error hook |

Services are started during provider boot and closed on application shutdown.
Nothing is global; independent applications and tests do not share managers.

## Configuration

The generated skeleton includes one config module per infrastructure area.

### Cache

```python
# config/cache.py
CONFIG = {
    "default": "default",
    "prefix": "klyro",
    "fallback": None,  # optional store name for FailoverCache
    "stores": {
        "default": {
            "driver": "memory",  # memory | redis | null
            "prefix": "klyro",
            "default_ttl": 300,
            "url": None,  # redis://...
        }
    },
}
```

```python
cache = app.container.resolve(CacheManager)
store = cache.store()
await store.set("user:1", {"name": "Ada"}, ttl=60)
value = await store.get("user:1")
await store.increment("requests", namespace="metrics")
await store.clear(namespace="users")
```

Values are JSON-serialized. TTLs are in seconds. Namespaces are explicit and
clearing one namespace does not remove another. In-memory operations are
protected by an `asyncio` lock and are safe within one process.

Set `fallback` to another configured store name to wrap stores in
`FailoverCache`. Reads, writes, deletes, counters, TTL checks, and pings fall back
only when the primary raises `CacheError`; health checks still report each raw
store separately.

### Queue

```python
# config/queue.py
CONFIG = {
    "driver": "memory",  # memory | redis
    "queue": "default",
    "url": None,
    "max_attempts": 3,
    "retry_delay": 5,
    "retry_backoff": True,
    "retry_max_delay": 300,
    "retry_jitter": 0.1,
    "job_timeout": 300,
    "poll_interval": 0.1,
    "worker_concurrency": 1,
    "max_queue_size": None,
    "idempotency_ttl": 86400,
}
```

```python
from dataclasses import dataclass

from klyro_infrastructure import Job, JobContext


@dataclass(slots=True)
class SendWelcomeEmail(Job):
    user_id: int
    max_attempts = 5
    timeout = 30

    async def handle(self, context: JobContext) -> None:
        service = context.container.resolve(EmailService)
        await service.send_welcome(self.user_id)


queue = app.container.resolve(QueueManager)
await queue.dispatch(SendWelcomeEmail(user_id=1))
await queue.work()
```

Jobs must be dataclasses (or override `payload()`) and their payloads must be
JSON serializable. Register job classes in the application's `JobRegistry`
before dispatching them. Jobs receive a `JobContext` with the container, manager,
job ID, and attempt number; they never receive request or ORM session objects.

The in-memory queue supports delays, retries, timeouts, failed-job inspection,
retry, flush, and graceful worker shutdown. It is process-local. Use the Redis
driver when web and worker processes must share jobs. `queue:work --once`
processes at most one available job and exits.

Retries use exponential backoff with jitter by default. Set `retry_backoff=False`
to keep a fixed `retry_delay`. `max_queue_size` rejects dispatch when the queue is
saturated. Pass `idempotency_key` to `dispatch()` or declare `idempotency_key` on
the job class to deduplicate repeated dispatch within `idempotency_ttl`; job
handlers should still be idempotent because delivery is at-least-once.

### Events

```python
from dataclasses import dataclass

from klyro_infrastructure import Event, listener


@dataclass(frozen=True, slots=True)
class UserCreated(Event):
    user_id: int


@listener(UserCreated, priority=10)
async def send_welcome(event: UserCreated) -> None: ...


dispatcher = app.container.resolve(EventDispatcher)
dispatcher.discover("app.listeners")
await dispatcher.dispatch(UserCreated(user_id=1))
```

Listeners are ordered by descending priority, then registration order. Both
sync and async callbacks are supported. `raise_errors=True` re-raises listener
failures after all listeners have run. Queued listeners are serialized through
the queue, so the event payload must be JSON serializable. Subscribers and
`discover_listeners()`/`discover_subscribers()` provide package discovery.

### Storage

```python
# config/storage.py
CONFIG = {
    "default": "local",
    "disks": {
        "local": {
            "driver": "local",
            "root": "storage/app",
            "public_base_url": None,
            "upload_limit": 20 * 1024 * 1024,
        }
    },
}
```

```python
storage = app.container.resolve(StorageManager)
disk = storage.disk()
await disk.put("avatars/1.png", content, content_type="image/png")
assert await disk.exists("avatars/1.png")
async for chunk in disk.stream("avatars/1.png"):
    ...
assert await disk.url("avatars/1.png") == "https://cdn.example.test/avatars/1.png"
```

Local keys are confined to the configured root. Absolute paths, `..`, empty
segments, drive letters, and NUL bytes are rejected. Byte and streamed uploads
enforce `upload_limit`. Streamed writes use a temporary file and atomic replace
where the platform supports it.

S3-compatible disks use `driver="s3"`, `bucket`, `region`, `endpoint_url`, and
optional credentials. `url()` returns a presigned URL. Access control is the
bucket's responsibility; the default local disk is private unless served by the
application or a configured public base URL.

### Scheduler

```python
# config/scheduler.py
CONFIG = {
    "timezone": "UTC",
    "lock_driver": "memory",  # memory | redis
    "redis_url": None,
    "lock_timeout": 3600,
}
```

```python
from klyro_infrastructure import ScheduleRegistry


def register_schedules(registry: ScheduleRegistry) -> None:
    registry.interval("sync", sync_catalog, minutes=5)
    registry.daily("report", build_report, hour=2, minute=30, timezone="UTC")
    registry.weekly("cleanup", cleanup, day_of_week="sun", hour=3)
    registry.monthly("invoice", run_invoices, day=1, hour=4)
```

```bash
klyro schedule:list
klyro schedule:run
```

`schedule:run` runs in the foreground without an HTTP server. The in-memory lock
prevents overlapping runs within one process. The Redis lock coordinates
multiple scheduler processes when a real Redis service is configured. A task
failure is logged, reported to the optional error handler, and does not stop
other schedules.

### Observability

```python
# config/observability.py
CONFIG = {
    "json_logging": True,
    "log_level": "INFO",
    "metrics_enabled": True,
    "tracing_enabled": False,
    "service_name": "my-app",
    "health_on_startup": False,
    "request_middleware": True,
}
```

- `ObservabilityMiddleware` adds request and correlation IDs, emits request
  counters/histograms, and reports unhandled errors. It stores both IDs in
  `request.state` and echoes them in response headers.
- `request_context()` binds correlation IDs for jobs, scripts, and background
  work.
- `JsonFormatter` and `configure_logging()` produce structured logs.
- `Metrics` supports counters, gauges, and histograms with validated names and
  bounded label values.
- `HealthRegistry` exposes `check()`, `readiness()`, and `liveness()`; registered
  checks may be critical or non-critical.
- `DatabasePoolMetrics` and `QueueMetrics` collect optional database-pool and
  queue gauges.
- Tracing defaults to `NullTracer`. Set `TRACING_ENABLED=true` and install the
  `otel` extra to use `OpenTelemetryTracer`.

Health responses are application-defined; the registry returns data and does
not install routes automatically.

## CLI

```bash
klyro cache:clear [--store NAME] [--namespace NAME]
klyro queue:work [--once]
klyro queue:failed [--json]
klyro queue:retry JOB_ID [--all]
klyro queue:flush [--force]
klyro schedule:run
klyro schedule:list
```

Commands load `bootstrap.app:app`. If `InfrastructureServiceProvider` is not
registered, they fail with a clear error.

## Honest capability and test coverage

| Capability | Default suite | Live integration status |
| --- | --- | --- |
| In-memory cache | Certified | N/A |
| Redis cache | Contract tests with fakeredis | Not certified without Redis |
| In-memory queue | Certified | N/A |
| Redis queue (arq) | Adapter only | Not certified without Redis |
| Local storage | Certified | N/A |
| S3 storage | Adapter only | Not certified without S3/MinIO |
| Memory scheduler lock | Certified | N/A |
| Redis scheduler lock | Adapter only | Not certified without Redis |
| Logging, metrics, health, middleware | Certified | N/A |
| OpenTelemetry tracing | No-op default; adapter | Not certified without an OTel backend |

Set `KLYRO_TEST_REDIS_URL`, `KLYRO_TEST_S3_BUCKET`, and the other
`KLYRO_TEST_S3_*` variables to run optional live tests. They skip cleanly when
the services are absent. No Redis, S3, or tracing capability is claimed as
certified from this repository's default environment.

## Deliberate limits

- No frontend, template engine, or asset pipeline.
- No multipart parser; callers pass bytes or async byte streams.
- No queue protocol beyond the provided in-memory and arq adapters.
- No database replication, Kubernetes integration, or Docker requirement.
- No automatic health routes; applications choose their HTTP shape.
- No request/session objects in background jobs or queued events.

## Related guides

- [Configuration](../framework/configuration.md)
- [Service providers](../framework/providers.md)
- [CLI reference](../framework/cli.md)
- [Architecture](../framework/architecture.md)

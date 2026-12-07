# Queues

Queues run background jobs with retries, delays, timeouts, concurrency limits, and
failed-job inspection.

```python
from dataclasses import dataclass

from klyro_infrastructure import Job, JobContext


@dataclass(slots=True)
class SendEmail(Job):
    user_id: int
    max_attempts = 5
    timeout = 30

    async def handle(self, context: JobContext) -> None:
        service = context.container.resolve(EmailService)
        await service.send(self.user_id)


await queue.dispatch(SendEmail(user_id=1))
await queue.work()
```

Jobs must be dataclasses or override `payload()`, and payloads must be JSON
serializable. Register job classes before dispatch. Jobs receive a `JobContext`
with the container, manager, job ID, and attempt number.

## Configuration

```python
QueueConfig(
    driver="memory",
    max_attempts=3,
    retry_delay=5,
    retry_backoff=True,
    retry_max_delay=300,
    retry_jitter=0.1,
    worker_concurrency=4,
    max_queue_size=10_000,
    idempotency_ttl=86_400,
)
```

- `max_queue_size` rejects dispatch when saturated.
- `idempotency_key` deduplicates repeated dispatch and returns the original job ID.
- Retries use exponential backoff with jitter by default.
- `worker_concurrency` bounds concurrent handlers.

## Operations

```bash
klyro queue:work
klyro queue:failed
klyro queue:retry JOB_ID --all
klyro queue:flush --force
```

In-memory queues are process-local. Redis/arq is optional and not live-certified
without `KLYRO_TEST_REDIS_URL`. Handlers must be idempotent where duplicate
delivery is possible.

See [Infrastructure](../infrastructure/index.md) and
[Scalability](../scalability/index.md).

# klyro-infrastructure

Enterprise infrastructure for Klyro: async cache, queues, events, storage,
scheduling, structured logging, metrics, health checks, and tracing hooks.

```python
from klyro_infrastructure import CacheManager, EventDispatcher, QueueManager

cache = app.container.resolve(CacheManager)
queue = app.container.resolve(QueueManager)

await cache.store().set("user:1", {"name": "Ada"}, ttl=60)
assert await cache.store().get("user:1") == {"name": "Ada"}

await queue.dispatch(SendWelcomeEmail(user_id=1))
await queue.work()
```

Adapters:

- Cache: in-memory, Redis, null
- Queue: in-memory, Redis (arq)
- Storage: local filesystem, S3-compatible
- Scheduler: APScheduler with memory/Redis locks
- Observability: structured logs, metrics, health, optional OpenTelemetry

Redis, S3, and OpenTelemetry adapters are optional extras. Live integration
claims require configured external services; the default suite certifies the
in-memory/local implementations only.

Licensed under the MIT License.

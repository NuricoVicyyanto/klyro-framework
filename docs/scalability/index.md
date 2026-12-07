# Scalability

Klyro web processes are stateless by default. Scale horizontally by running
multiple ASGI processes behind a reverse proxy, but move shared state out of
process-local adapters.

## Stateless web tier

Safe to run in multiple instances when configured with shared services:

- application processes and reverse proxy
- stateless controllers and JSON/HTML rendering
- database connections using a shared PostgreSQL/MySQL service
- local static assets served by each instance or a CDN

Not shared automatically between processes:

- in-memory cache
- in-memory sessions
- in-memory rate limits
- in-memory queue
- in-memory scheduler locks
- in-memory reset tokens

Use Redis or a database-backed adapter for state that must be shared. See the
security and infrastructure guides for the supported adapters.

## Recommended topology

```text
load balancer / reverse proxy
├── klyro serve process 1
├── klyro serve process 2
├── klyro queue:work process(es)
└── one scheduler process
        │
        ├── external PostgreSQL/MySQL
        ├── external Redis
        └── optional S3-compatible storage
```

Run workers with bounded concurrency (`queue.worker_concurrency`) and one
scheduler per schedule set unless Redis locks are configured.

## Backpressure

- Configure `server.max_concurrent_requests` when the upstream proxy does not
  enforce concurrency.
- Configure `server.request_timeout` and database/cache timeouts.
- Bound queue worker concurrency and avoid unbounded `asyncio.create_task`.
- Set `queue.max_queue_size` to reject dispatch when the queue is saturated
  instead of growing memory without bound.
- Use request body limits through `server.max_body_size`.
- Use queue idempotency keys for dispatch deduplication where duplicate requests
  are possible.

`max_queue_size` is enforced before a new envelope is accepted, after the
idempotency lookup, so retries of the same idempotency key still return the
original job id under pressure. The Redis adapter's size check is best-effort
because delayed and ready jobs may use different Redis structures.

At-least-once queue semantics mean job handlers should be idempotent when
duplicate execution is possible.

## Scaling databases

- Use external PostgreSQL/MySQL for multiple application hosts.
- Tune pool size per process; total pool connections must fit the database limit.
- Keep sessions short and never share a session across concurrent tasks.
- Use eager loading and pagination to avoid N+1 queries and large result sets.
- Test migrations against a staging copy before rolling deployment.

## Scalability checklist

- [ ] Shared session/cache/rate-limit/queue backend configured.
- [ ] Pool sizes fit total process count and database capacity.
- [ ] Worker concurrency bounded.
- [ ] One scheduler or Redis lock coordination.
- [ ] Reverse proxy request/body/timeout limits configured.
- [ ] Health/readiness checks used by the load balancer.
- [ ] Rolling restart drains workers and finishes active jobs.
- [ ] Static assets served by a CDN or shared storage.

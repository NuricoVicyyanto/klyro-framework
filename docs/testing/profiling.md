# Profiling

Profiling is opt-in and development-oriented. Normal production requests should
not pay the profiling cost unless explicitly enabled.

## Request profiling

```python
from klyro_database import DatabaseManager
from klyro_testing import ProfilingMiddleware

app.add_middleware(
    ProfilingMiddleware.from_app(
        app,
        database=app.container.resolve(DatabaseManager),
        metrics=app.container.resolve(Metrics),
        slow_ms=100,
        n_plus_one_threshold=5,
        memory=True,
    )
)
```

`from_app()` enables profiling only when `app.debug` is true unless `enabled=` is
passed explicitly.

The middleware records:

- request duration
- route
- SQL query count
- slow queries over `slow_ms`
- repeated normalized SQL patterns (N+1 signal)
- optional peak memory via `tracemalloc`

It stores a `ProfileReport` in `request.state["profile"]`, adds a `Server-Timing`
header, and optionally records metrics:

- `http.request.duration_ms`
- `db.query.count`
- `db.slow_queries`
- `db.n_plus_one`

No SQL parameters are stored. Sensitive values are not included in labels.

## SQL profiler

```python
from klyro_testing import SQLQueryProfiler

profiler = SQLQueryProfiler(slow_ms=50, n_plus_one_threshold=5)
profiler.attach(database_manager)
try:
    ...
finally:
    profiler.detach()
```

The profiler normalizes literals and numbers to detect repeated query shapes.
Attach/detach per request if multiple requests may execute concurrently.

## Background jobs

```python
from klyro_testing import profile_job

async with profile_job("send-email", memory=True) as profile:
    await send_email()
print(profile.to_dict())
```

The yielded profile is updated when the context exits.

## Interpreting results

- **Slow queries**: inspect indexes, filters, and remote database latency.
- **N+1 signals**: look for repeated queries inside loops; use eager loading with
  the existing relationship helpers.
- **High memory**: inspect response sizes, large query result sets, and streaming.
- **Slow middleware**: reduce synchronous work and external calls in middleware.

## Production guidance

- Do not enable the profiler globally in production.
- Use metrics/tracing/APM for sampling production performance.
- Keep `Server-Timing` limited to trusted clients or remove it at the edge.
- Never log SQL parameters from authentication/payment/security flows.

## Limitations

- No flame graphs or CPU sampling profiler.
- No complete APM backend.
- `tracemalloc` memory values are process-wide, not per request.
- Middleware timing is represented by the total pipeline duration; per-middleware
  timings require the application's own instrumentation.

# Upgrade Guide

This guide covers upgrades between Klyro release lines. v0.9.0 is additive for
the public API: no documented v0.1–v0.8 API is removed or renamed. Some default
runtime behavior changes are listed below.

## Upgrading to 0.9.0

### 1. Update packages

Upgrade all Klyro distributions together. Do not mix a new `klyro-core` with an
older CLI or infrastructure package.

```bash
uv add "klyro-core==0.9.0" "klyro-cli==0.9.0"
uv add "klyro-database==0.9.0" "klyro-infrastructure==0.9.0"
uv add "klyro-security==0.9.0" "klyro-view==0.9.0"
uv add "klyro-api==0.9.0" "klyro-vite==0.9.0"
uv add --dev "klyro-testing==0.9.0"
```

If a package is not yet available on the configured index, upgrade from the
matching source checkout or wheel set and verify versions before deploying.

### 2. Run diagnostics

```bash
uv run klyro doctor
uv run klyro config:check
```

In a production-like environment with production configuration:

```bash
uv run klyro config:check --strict
uv run klyro doctor --production
```

The strict commands fail closed on missing production settings. They are
diagnostics, not a replacement for an application security review.

### 3. Review behavior changes

#### Queue retries

`QueueConfig` now defaults to exponential backoff with jitter:

```python
from klyro_infrastructure import QueueConfig

config = QueueConfig(
    retry_backoff=True,  # default; previously fixed retry_delay
    retry_max_delay=300,
    retry_jitter=0.1,
)
```

To preserve the old fixed-delay behavior:

```python
QueueConfig(retry_backoff=False)
```

#### Queue worker concurrency

`worker_concurrency` defaults to `1`, preserving the previous single-worker
behavior. Increase it only when handlers are safe to run concurrently and the
backend can support it.

#### Request limits

`server.max_body_size`, `server.request_timeout`, and
`server.max_concurrent_requests` default to unlimited/disabled for existing
applications. New generated projects set a 16 MiB body limit and a 30-second
request timeout. Add explicit values in production:

```python
"server": {
    "max_body_size": 16 * 1024 * 1024,
    "request_timeout": 30,
    "max_concurrent_requests": None,
},
```

Oversized bodies return `413`; exceeded request timeouts return `504`.

#### Router

Static-route matching now uses an index and is substantially faster. Route
registration order is preserved for static/dynamic conflicts. No route syntax or
public API changes are required.

#### Generated projects

New projects include `/health/ready` and `/health/live`, request-limit settings,
`APP_KEY` scaffolding, and the `klyro-testing`/benchmark tooling. Existing
projects are not rewritten automatically; add the routes and settings manually if
you want them.

### 4. Adopt optional additions

- `QueueManager.dispatch(..., idempotency_key="...")` deduplicates repeated
  dispatch within `idempotency_ttl`.
- `Job.idempotency_key` declares a stable key at the job-class level.
- `CacheConfig(fallback="store")` wraps stores in `FailoverCache`.
- `klyro benchmark` and `klyro_testing.run_benchmarks()` provide local
  performance measurements and baseline comparison.
- `HealthRegistry` readiness/liveness checks can be exposed by application routes.

### 5. Verify

```bash
uv run pytest
uv run klyro migrate
uv run klyro benchmark --iterations 1000 --compare benchmarks/results/v0.9.0.json
```

Run the benchmark comparison on the same hardware, Python build, and load
conditions as the baseline. Different environments are not comparable.

## Documentation location changes

Deployment and release documentation moved in v0.9.0:

| Old path | New path |
| --- | --- |
| `docs/operations/deployment.md` | `docs/deployment/index.md` |
| `docs/operations/releasing.md` | `docs/release/publishing.md` |

New sections cover performance, scalability, production hardening,
observability, and compatibility.

## Rollback

Klyro does not provide automatic rollback. Keep the previous package set and
database migration state available. Migrations should be reviewed for
reversibility before deployment; use the framework's rollback commands only
against a verified backup or staging copy.

## Future 1.0

v1.0.0 has not started. Any future deprecation will be documented for at least
one minor release before removal; v0.9.0 introduces no new deprecations.

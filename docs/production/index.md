# Production Configuration and Hardening

Production behavior is validated through `SecurityConfig`, application config,
and the strict diagnostics commands.

## Required production settings

```bash
APP_ENV=production
APP_DEBUG=false
APP_KEY=<strong-random-secret>
DATABASE_URL=postgresql+asyncpg://...
REDIS_URL=redis://...
MAX_BODY_SIZE=16777216
REQUEST_TIMEOUT=30
MAX_CONCURRENT_REQUESTS=
TRUSTED_HOSTS=example.com
TRUSTED_PROXIES=10.0.0.0/8
CORS_ALLOWED_ORIGINS=https://app.example.com
CSRF_ENABLED=true
RATE_LIMIT_ENABLED=true
LOG_JSON=true
```

Validation commands:

```bash
klyro config:check --strict
klyro doctor --production
```

Strict validation checks environment, debug mode, application key, CSRF, rate
limiting, trusted hosts, CORS credential safety, session-cookie behavior, and
database configuration. It exits non-zero on critical errors and never prints
secret values.

## Request lifecycle limits

- `server.max_body_size` rejects oversized bodies with `413`.
- `server.request_timeout` returns `504` when a request exceeds the limit.
- `server.max_concurrent_requests` bounds the in-process pipeline; leave empty
  when the reverse proxy already enforces concurrency.
- Streaming responses and static files are closed after completion or disconnect.

## Failure behavior

| Dependency | Behavior |
| --- | --- |
| Database | Failures are surfaced; health checks report unhealthy. No silent fallback. |
| Optional cache | Cache errors raise `CacheError` unless a failover store is configured. |
| Queue dispatch | Errors are visible to the caller; failed jobs are stored for inspection. |
| Queue workers | Job timeouts/retries/failure are recorded; workers stop accepting new work on shutdown. |
| Session/cache Redis | Missing Redis raises startup/config errors when Redis is selected. |
| Storage | Local path/security/upload failures raise explicit storage errors. |
| Scheduler | Task failure is logged/reported and other tasks continue. |

An optional subsystem should only be treated as non-critical if the application
explicitly configures that behavior and health checks reflect it.

## Graceful shutdown

ASGI processes should receive `SIGTERM`; workers finish their current job. Set
process-manager stop timeouts longer than the configured job/request timeout.
In-flight requests must not observe request state from another request.

## Secrets

- Load secrets from the process environment or a secret manager.
- Do not commit `.env` files.
- Never log configuration values marked secret.
- Rotate exposed API/PyPI/application keys immediately.
- `safe_config`, debug middleware, and diagnostics redact credentials and URLs.

## Production checklist

- [ ] `APP_ENV=production`
- [ ] `APP_DEBUG=false`
- [ ] Strong `APP_KEY`
- [ ] External database with migrations applied
- [ ] Shared Redis for sessions/cache/rate limits when multi-process
- [ ] Explicit trusted hosts/proxies and CORS origins
- [ ] Secure cookies through HTTPS
- [ ] Request body/timeout/concurrency limits
- [ ] Health/readiness endpoints monitored
- [ ] Logs redact secrets and sensitive headers
- [ ] Backups and restore procedure tested
- [ ] Rollback/rolling deployment plan tested

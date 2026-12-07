# Deployment

Klyro runs directly on a VM or bare metal. Docker is supported by ordinary Python
deployment tooling but is not required.

A typical production topology is:

```text
reverse proxy (TLS)
├── klyro serve (ASGI web process)
├── klyro queue:work (one or more queue workers)
└── klyro schedule:run (one scheduler process)
        │
        ├── PostgreSQL/MySQL or SQLite
        ├── Redis (optional: shared cache/sessions/queue/rate limits)
        └── S3-compatible storage (optional)
```

Run exactly one scheduler process per schedule set unless the configured Redis
lock is used for coordination.

## Production configuration

- Set `APP_ENV=production` or `KLYRO_ENV=production`.
- Keep `APP_DEBUG=false`.
- Set secure session cookies. Production forces secure session cookies when
  `SecurityServiceProvider` is used.
- Use explicit `TRUSTED_HOSTS`, `TRUSTED_PROXIES`, and CORS origins.
- Point `DATABASE_URL` at the production database.
- Set a strong application-level secret through the environment if the
  application uses one.
- Use Redis-backed sessions/rate limits when running multiple web processes.
- Run `klyro migrate` before starting a new application version.

```bash
export APP_ENV=production
export DATABASE_URL="postgresql+asyncpg://user:password@db.example.com/app"
export REDIS_URL="redis://redis.example.com:6379/0"
```

## Web process

```bash
uv run klyro serve --host 127.0.0.1 --port 8000
```

Put Nginx, Caddy, or another TLS-terminating reverse proxy in front of Uvicorn.
Forward `Host`, `X-Forwarded-For`, and `X-Forwarded-Proto`, and trust only the
proxy networks in Klyro configuration.

Example Nginx location:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}

location /static/ {
    alias /srv/klyro/public/static/;
    expires 1h;
    add_header Cache-Control "public";
}
```

## Request limits

Set explicit limits in the application's server configuration:

```python
# config/server.py
CONFIG = {
    "host": os.getenv("APP_HOST", "127.0.0.1"),
    "port": os.getenv("APP_PORT", "8000"),
    "max_body_size": os.getenv("MAX_BODY_SIZE", str(16 * 1024 * 1024)),
    "request_timeout": os.getenv("REQUEST_TIMEOUT", "30"),
    "max_concurrent_requests": os.getenv("MAX_CONCURRENT_REQUESTS", ""),
}
```

Oversized bodies return `413`; timed-out requests return `504`. Leave
`max_concurrent_requests` empty when the reverse proxy already bounds
concurrency. Configure matching body and timeout limits at the proxy as well.

## Worker process

```bash
uv run klyro queue:work
```

`queue:work` runs in the foreground and stops gracefully on `SIGINT`/`SIGTERM`.
Use a process supervisor. In-memory queues are process-local; use the Redis queue
driver when web and worker processes must share jobs.

Bound worker concurrency with `queue.worker_concurrency` (default `1`). Retries
use exponential backoff with jitter by default; use idempotency keys when
duplicate dispatch is possible. Size `TimeoutStopSec` longer than the configured
job timeout so the worker can finish or record its current job.

## Scheduler process

```bash
uv run klyro schedule:run
```

The scheduler does not require an HTTP server. It runs registered tasks in the
foreground and handles failures without stopping the process. Use Redis locks
when more than one scheduler process could start the same task.

## systemd examples

Web:

```ini
[Unit]
Description=Klyro web
After=network.target

[Service]
Type=simple
User=klyro
WorkingDirectory=/srv/klyro
EnvironmentFile=/srv/klyro/.env
ExecStart=/srv/klyro/.venv/bin/klyro serve --host 127.0.0.1 --port 8000
Restart=on-failure
KillSignal=SIGTERM
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
```

Worker:

```ini
[Unit]
Description=Klyro queue worker
After=network.target

[Service]
Type=simple
User=klyro
WorkingDirectory=/srv/klyro
EnvironmentFile=/srv/klyro/.env
ExecStart=/srv/klyro/.venv/bin/klyro queue:work
Restart=always
KillSignal=SIGTERM
TimeoutStopSec=60
```

Scheduler:

```ini
[Unit]
Description=Klyro scheduler
After=network.target

[Service]
Type=simple
User=klyro
WorkingDirectory=/srv/klyro
EnvironmentFile=/srv/klyro/.env
ExecStart=/srv/klyro/.venv/bin/klyro schedule:run
Restart=always
KillSignal=SIGTERM
TimeoutStopSec=60
```

Adjust paths, users, and timeouts to the deployment.

## Health and readiness

Generated projects expose three registered routes:

- `GET /health` — default database connection check
- `GET /health/ready` — `HealthRegistry` readiness across critical dependencies
- `GET /health/live` — process liveness

Use readiness for load-balancer routing and liveness for process supervision.
Existing applications can add equivalent routes backed by `HealthRegistry`.
Health responses must not expose secrets or stack traces.

Do not expose detailed error pages in production. Klyro error pages suppress
internal details; reverse proxies should do the same.

## Failure recovery

- Inspect failed jobs: `klyro queue:failed`.
- Retry one job: `klyro queue:retry JOB_ID`.
- Retry every failed job: `klyro queue:retry --all`.
- Delete failed jobs: `klyro queue:flush --force`.
- Clear view cache after deployment if templates changed unexpectedly:
  `klyro view:clear`.
- Check scheduler task state and logs; a failed task is logged and other tasks
  continue.
- Restore service after a failed migration by rolling back the application
  version and using a tested database backup/recovery procedure.

## Graceful shutdown

The application closes containers and registered providers on shutdown. The queue
worker finishes the in-flight job before stopping. External process managers
should send `SIGTERM` and allow enough time for shutdown before `SIGKILL`.

## Limitations

- No Kubernetes manifests or orchestration layer is included.
- No database replication or automatic failover is implemented.
- No Docker requirement; container images are application-specific.
- No production security certification is claimed.

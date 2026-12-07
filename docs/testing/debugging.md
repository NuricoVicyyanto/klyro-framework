# Debugging and Diagnostics

Klyro diagnostics are development-oriented and must never leak secrets in
production. `klyro-testing` provides redaction, request/route/middleware/container
inspection, and enhanced exception formatting without implementing a custom
debugger.

## Redaction

```python
from klyro_testing import redact_headers, redact_mapping, safe_config

redact_mapping({"password": "x", "nested": {"api_token": "y"}})
redact_headers({"Authorization": "Bearer x", "Accept": "json"})
safe_config(app)
```

Sensitive keys include password, secret, token, API/private key, credential,
authorization, cookie, session, and CSRF. Database URLs with embedded passwords
are redacted. `safe_config()` uses `Config.redacted()` plus recursive URL
redaction.

## Request inspection

```python
from klyro_testing import snapshot_request

snapshot = snapshot_request(request)
```

The snapshot contains method, path, route name, query keys/values, redacted
headers, client IP, body size, and request ID. Request bodies are not copied into
diagnostics.

## Route, middleware, and DI diagnostics

```python
from klyro_testing import inspect_container, inspect_middleware, inspect_routes

for route in inspect_routes(app):
    print(route.method, route.path, route.name, route.handler)

print(inspect_middleware(app))
print(inspect_container(app))
```

`inspect_container()` returns binding names only; values are never exposed.

## Exception formatting

```python
from klyro_testing import format_exception

message = format_exception(exc, debug=app.debug)
```

Production mode returns only `Internal Server Error`. Tracebacks are available
only when debug is explicitly enabled.

## Debug middleware

```python
from klyro_testing import DebugMiddleware

if app.debug:
    app.add_middleware(DebugMiddleware(enabled=True))
```

It records a redacted request snapshot in `request.state["debug_request"]` and
adds `X-Debug-Mode: 1`. Do not enable it in production.

## CLI diagnostics

```bash
klyro debug:routes
klyro debug:config
klyro config:check
klyro db:check
klyro doctor
```

- `debug:routes` prints route method/path/name/handler.
- `debug:config` prints redacted configuration.
- `config:check` validates required keys and reports success/failure.
- `db:check` checks every configured database connection.
- `doctor` checks Python, Klyro/dependency versions, environment, configuration,
  database, cache, queue, storage health, and storage permissions.

`doctor` exits non-zero only for errors; warnings are actionable but do not fail
the command. Secret values are never printed.

## Production safety

- Keep `APP_DEBUG=false`.
- Do not mount debug middleware or profiler middleware in production.
- Do not expose diagnostics endpoints publicly.
- Review reverse-proxy error pages for internal paths and stack traces.
- Use structured logs and metrics for production observability instead of
  debug snapshots.

## Troubleshooting checklist

- **Application import fails**: run `klyro doctor` and check the project root.
- **Database unhealthy**: run `klyro db:check`; verify `DATABASE_URL`.
- **Cache/queue unhealthy**: check Redis configuration and connectivity.
- **Storage permission errors**: verify the configured root exists and is
  writable.
- **Production debug warning**: set `APP_DEBUG=false`.
- **Trusted hosts warning**: configure `security.trusted_hosts` and
  `security.trusted_proxies`.

# Middleware

Middleware wraps request handling. The first registered middleware is the
outermost layer.

```python
from klyro import NextHandler, Request, Response


class RequestIdMiddleware:
    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-App", "klyro")
        return response


app.add_middleware(RequestIdMiddleware())
```

A middleware may also be an async callable with the same shape.

## Ordering

```python
app.add_middleware(A())  # outermost
app.add_middleware(B())
app.add_middleware(C())  # innermost
```

## Built-in middleware

- `ObservabilityMiddleware` — request/correlation IDs, metrics, tracing, errors.
- `StaticFilesMiddleware` — safe static file serving.
- `ViewContextMiddleware` — Jinja2 request context.
- `TrustedHostMiddleware` — `Host` validation.
- `CorsMiddleware` — explicit-origin CORS.
- `SecurityHeadersMiddleware` — security headers/HSTS.
- `RateLimitMiddleware` — fixed-window limits.
- `SessionMiddleware` — server-side sessions and cookies.
- `AuthenticationMiddleware` — principal resolution.
- `CsrfMiddleware` — session-backed CSRF.
- `AuthorizationMiddleware` — route rules/policies.
- `DebugMiddleware` / `ProfilingMiddleware` — development diagnostics.

## Generate

```bash
klyro make:middleware AuditMiddleware
```

See [Web security](../security/web-security.md) and
[Observability](../observability/index.md).

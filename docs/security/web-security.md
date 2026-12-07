# Web Security

`klyro-security` provides explicit-origin CORS, session CSRF protection, security
headers, trusted-host validation, trusted-proxy utilities, rate limiting, safe
redirect validation, secure cookie defaults, and login brute-force protection.

These controls reduce common risks but are not a production security
certification. Combine them with TLS, network controls, dependency updates,
monitoring, backups, and application-specific review.

## CSRF

CSRF is enabled by default and requires a session.

```python
# HTML form
<input type="hidden" name="_csrf_token" value="{{ csrf_token(request) }}">

# JSON/fetch request
headers = {"X-CSRF-Token": csrf_token(request)}
```

```python
from klyro_security import csrf_token
```

Unsafe methods (`POST`, `PUT`, `PATCH`, `DELETE`) require the token in the
configured header or in an `application/x-www-form-urlencoded` body when a
session cookie is present. Requests without a session cookie have no ambient
authenticated state to protect and pass through. Safe methods generate the token.
Configure with:

```python
"csrf": {
    "enabled": True,
    "header_name": "x-csrf-token",
    "field_name": "_csrf_token",
    "safe_methods": ("GET", "HEAD", "OPTIONS", "TRACE"),
    "exempt_paths": ("/webhooks/provider",),
}
```

Only exempt endpoints that authenticate the request by another mechanism, such as
a verified webhook signature. The package does not parse multipart bodies; use
the header for file-upload requests. Login CSRF is not separately protected for a
first request without a session cookie; obtain the token from a safe page before
submitting credentials in browser flows.

## CORS

Origins must be explicit. Wildcards are rejected when credentials are enabled.

```python
"cors": {
    "allowed_origins": ("https://app.example.com",),
    "allow_credentials": True,
    "allowed_methods": ("GET", "POST", "PUT", "PATCH", "DELETE"),
    "allowed_headers": ("Content-Type", "Authorization", "X-CSRF-Token"),
    "expose_headers": ("X-Request-ID",),
    "max_age": 600,
}
```

The middleware only emits `Access-Control-Allow-Origin` for a matching origin,
adds `Vary: Origin`, handles preflight `OPTIONS`, and sets credentials only after
configuration validation.

## Security headers

Defaults:

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy` disabling camera, microphone, and geolocation
- `Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'`
- HSTS on HTTPS with `max-age=31536000; includeSubDomains`
- `Cache-Control: no-store` on responses that set cookies

Configure or disable individual headers through `security.security_headers`.
CSP must be tailored to the application's real asset and API origins.

## Trusted hosts and proxies

```python
"trusted_hosts": ("example.com", "*.example.org"),
"trusted_proxies": ("10.0.0.0/8", "192.168.0.0/16"),
```

A configured trusted-host list rejects unknown `Host` headers with `400`.
Trusted proxies are used for forwarded client IPs, forwarded HTTPS detection, and
secure-cookie decisions. Only trust proxy headers when the direct peer is in the
configured proxy networks.

Utilities are public:

```python
from klyro_security import client_ip, host_allowed, request_is_secure
```

## Rate limiting

```python
"rate_limit": {
    "enabled": True,
    "driver": "memory",  # memory | redis
    "limit": 120,
    "window": 60,
    "login_limit": 5,
    "login_window": 300,
    "redis_url": None,
}
```

`RateLimitMiddleware` applies a fixed-window limit per client address and path,
returning `429 Too Many Requests` with `Retry-After`. `InMemoryRateLimiter` is
process-local. Use `RedisRateLimiter` when multiple processes must share limits.

Login attempts use the same abstraction with `login_limit` and `login_window`.
A successful login resets the identifier counter. Combine application-level
limits with edge/proxy limits for internet-facing systems.

## Safe redirects

```python
from klyro_security import is_safe_redirect

target = request.query_params.get("next", "/")
if not is_safe_redirect(target, allowed_hosts=("app.example.com",), require_https=True):
    target = "/"
return RedirectResponse(target)
```

Absolute redirects require an explicitly allowed host. Protocol-relative URLs,
backslashes, control characters, and `javascript:`, `data:`, `vbscript:`, and
`file:` schemes are rejected.

## Cookies

Session cookies default to `HttpOnly`, `SameSite=Lax`, `Path=/`, and no domain.
`Secure` is enabled automatically for HTTPS and forced in production. Do not set
a broad `Domain`, and avoid `SameSite=None` unless the deployment is HTTPS-only
and cross-site cookies are genuinely required.

## Login brute force and account enumeration

- Invalid identifiers and passwords receive the same `401 Invalid credentials`.
- Unknown users still trigger a dummy Argon2 verification.
- Login attempts are rate-limited before password verification.
- Password reset requests return the same external response for existing and
  missing accounts. The notifier is only called for existing active users.
- Audit events never contain passwords, raw tokens, session IDs, or cookies.

## Production checklist

- Terminate TLS at a trusted proxy or server and force HTTPS.
- Set `SESSION_SECURE=true` and keep `HttpOnly` enabled.
- Use Redis or another shared session/rate-limit store for multiple processes.
- Configure explicit `trusted_hosts`, `trusted_proxies`, and CORS origins.
- Tailor CSP and HSTS to the deployment.
- Run migrations for database tokens/RBAC before enabling those stores.
- Monitor `AuthenticationFailed`, `AuthorizationDenied`, `TokenRevoked`,
  `PasswordChanged`, and rate-limit responses.

See the full [security checklist](checklist.md) for application, data,
dependency, observability, and incident-response gates.

# Production Security Checklist

Use this before exposing a Klyro 1.x application to untrusted traffic. It is a
deployment checklist, not a formal certification.

## Configuration

- [ ] `APP_ENV=production` and `APP_DEBUG=false`.
- [ ] `APP_KEY` is strong, random, and loaded from a secret manager.
- [ ] No real secrets are committed or present in images.
- [ ] `klyro config:check --strict` exits 0.
- [ ] `klyro doctor --production` exits 0.
- [ ] Error responses expose no tracebacks, SQL, paths, or secrets.

## Network and transport

- [ ] TLS terminates at a trusted proxy or server; HTTP redirects to HTTPS.
- [ ] `trusted_proxies` contains only actual proxy networks.
- [ ] `trusted_hosts` is explicit.
- [ ] Forwarded headers are accepted only from trusted proxies.
- [ ] Request body, header, timeout, and concurrency limits are set at the edge
      and in `server.*` where appropriate.
- [ ] HSTS, CSP, and security headers are appropriate for the deployment.
- [ ] Database, Redis, and object storage are private and authenticated.

## Identity

- [ ] Argon2id password hashing is used.
- [ ] Sessions are server-side, regenerated at login, and invalidated at logout
      and password change.
- [ ] Cookies are `HttpOnly`, `Secure` in production, and use an appropriate
      `SameSite` value.
- [ ] API tokens can expire and be revoked.
- [ ] Reset tokens are single-use, expiring, and stored hashed.
- [ ] Login and reset endpoints are rate-limited.
- [ ] Account enumeration is avoided.
- [ ] Authorization is deny-by-default and tested for unauthenticated and
      unauthorized access.
- [ ] Superuser access is limited and audited.

## Web and data

- [ ] CSRF is enabled for cookie-authenticated unsafe methods.
- [ ] CORS origins are explicit; wildcard plus credentials is rejected.
- [ ] Redirect targets are validated.
- [ ] Templates autoescape user data.
- [ ] Uploads validate size, type, and storage paths.
- [ ] Static serving cannot expose source, `.env`, or secrets.
- [ ] SQL uses parameters; no raw predicate strings or dynamic identifiers from
      untrusted input.
- [ ] API resources expose only declared fields.
- [ ] Database accounts use least privilege and TLS where available.

## Shared state and operations

- [ ] Shared sessions, rate limits, cache, queue, and scheduler locks are used
      for multi-process deployments.
- [ ] Queue handlers are idempotent where duplicate delivery is possible.
- [ ] Backups are encrypted, access-controlled, and restore-tested.
- [ ] Health/readiness checks are wired to the load balancer.
- [ ] Logs redact secrets and use bounded-cardinality metric labels.
- [ ] Alerts cover error rate, latency, saturation, failed jobs, and unhealthy
      dependencies.
- [ ] An incident process covers credential rotation, token revocation, session
      invalidation, rollback, and notification.

## Release gate

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run bandit -r packages -x "*/templates/*,*/tests/*"
uv run pip-audit
uv run klyro config:check --strict
uv run klyro doctor --production
```

Passing this checklist is evidence of tested controls, not proof of
vulnerability-free operation. See [Security Model](security-model.md) and
[SECURITY.md](../../SECURITY.md).

# Security Checklist

Use this checklist before exposing a Klyro application to untrusted traffic. It
supplements, and does not replace, a deployment-specific threat model and review.

## Application configuration

- [ ] `APP_ENV=production` and `APP_DEBUG=false`.
- [ ] `APP_KEY` is a strong random value loaded from the environment or a secret
      manager, not committed and not reused between environments.
- [ ] Secrets are injected at runtime; `.env` files are absent from the image and
      repository.
- [ ] `klyro config:check --strict` exits successfully.
- [ ] `klyro doctor --production` exits successfully.
- [ ] Configuration snapshots, debug output, and logs do not print secret values.
- [ ] Error responses do not expose stack traces, SQL, file paths, or internals.

## Transport and proxies

- [ ] TLS terminates at a trusted proxy or the application; HTTP redirects to HTTPS.
- [ ] `trusted_proxies` contains only the proxy networks that actually front the app.
- [ ] `trusted_hosts` is explicit; wildcard hosts are avoided.
- [ ] Forwarded headers are accepted only from trusted proxies.
- [ ] HSTS and other security headers are enabled and tested.
- [ ] Request body, header, timeout, and concurrency limits are configured at the
      edge and, where appropriate, in `server.*`.

## Authentication and authorization

- [ ] Passwords use the framework's Argon2id hashing; no custom hashing is added.
- [ ] Session cookies are `HttpOnly`, `Secure` in production, and use an
      appropriate `SameSite` policy.
- [ ] Session IDs are rotated or invalidated appropriately at login/logout.
- [ ] API tokens are stored hashed and can be revoked.
- [ ] Password reset tokens are single-use, expiring, and stored hashed.
- [ ] Login and password-reset endpoints are rate-limited.
- [ ] Account enumeration is avoided in login and reset responses.
- [ ] Authorization is deny-by-default and enforced on every protected route.
- [ ] Policies/gates are covered by tests, including unauthenticated and
      unauthorized cases.
- [ ] Superuser or bypass access is limited and audited.

## Web threats

- [ ] CSRF is enabled for cookie-authenticated unsafe methods.
- [ ] CSRF exemptions are limited to endpoints with an independent authentication
      mechanism such as a verified webhook signature.
- [ ] CORS origins are explicit; wildcard origins are not combined with credentials.
- [ ] Redirect targets are validated; open redirects are prevented.
- [ ] Templates autoescape user-controlled values; raw HTML rendering is reviewed.
- [ ] Uploads validate size, type, and destination; storage paths cannot escape
      configured roots.
- [ ] Static file serving does not expose application source, `.env`, or secrets.
- [ ] Rate limits cover authentication, expensive endpoints, and public APIs.

## Data and database

- [ ] The production database uses a least-privilege account.
- [ ] Connections use TLS where the database service supports it.
- [ ] Credentials are not embedded in source, logs, or client-visible URLs.
- [ ] Migrations are reviewed and tested against a staging copy.
- [ ] Backups are encrypted, access-controlled, and restore-tested.
- [ ] Query logging is disabled or redacted in production.
- [ ] Sensitive columns are minimized and protected according to the threat model.

## Shared state and services

- [ ] Sessions, rate limits, cache, queue, and scheduler locks use shared backends
      when more than one process or host is used.
- [ ] Redis and object storage require authentication and network restrictions.
- [ ] Queue jobs are idempotent where at-least-once delivery is possible.
- [ ] Job payloads do not contain passwords, raw tokens, or unnecessary personal data.
- [ ] Scheduler coordination prevents duplicate execution.
- [ ] Service health and failure behavior are monitored.

## Dependencies and supply chain

- [ ] Dependencies are pinned or constrained and updated on a defined cadence.
- [ ] `pip-audit` is run in CI and reviewed; a clean run is not treated as a
      permanent guarantee.
- [ ] `bandit` is run in CI and findings are resolved or explicitly justified.
- [ ] Builds and releases use trusted CI, protected branches, and scoped tokens.
- [ ] Published artifacts are verified from the intended index and version.
- [ ] GitHub/PyPI/cloud credentials are rotated after exposure.

## Observability and response

- [ ] Request/correlation IDs are propagated and logged.
- [ ] Authentication failures, authorization denials, token revocation, password
      changes, and rate-limit spikes are monitored.
- [ ] Logs redact authorization headers, cookies, tokens, passwords, and secrets.
- [ ] Metrics avoid unbounded/high-cardinality labels.
- [ ] Alerts exist for error rate, latency, saturation, failed jobs, and unhealthy
      dependencies.
- [ ] An incident process covers credential rotation, token revocation, session
      invalidation, rollback, and user notification.
- [ ] Audit events are retained according to policy and protected from tampering.

## Release gate

Run and record:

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

A passing checklist is evidence of the controls tested here, not a claim that the
application is vulnerability-free.

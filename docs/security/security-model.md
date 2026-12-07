# Security Model

This document describes the security assumptions and controls of Klyro 1.0.0. It
is a design and review aid, not a penetration-test report or a guarantee.

## Assets

- user credentials, password hashes, API tokens, reset tokens;
- session identifiers and CSRF tokens;
- application secrets and database credentials;
- user data in the database;
- uploaded and served files;
- authorization policy and role assignments;
- audit and request metadata.

## Trust boundaries

```text
untrusted client
      │  TLS / HTTP
reverse proxy (trusted only when configured)
      │
ASGI application process
      ├── middleware (trusted hosts, CORS, rate limits, sessions, auth)
      ├── router/controllers (application code)
      ├── database / cache / queue / storage adapters
      └── optional Redis / S3 / PostgreSQL / MySQL
```

- Headers such as `X-Forwarded-For` are trusted only from configured
  `trusted_proxies`.
- The `Host` header is checked only when `trusted_hosts` is configured.
- Redis, databases, and object storage are trusted services and must be
  network-restricted and authenticated.
- Application code and installed dependencies are trusted; supply-chain controls
  are described in [SECURITY.md](../../SECURITY.md).

## Controls by area

### Authentication and sessions

- Argon2id password hashing runs off the event loop.
- Unknown users still trigger a dummy hash verification to reduce timing leakage.
- Login failures are rate-limited and use a uniform error response.
- Sessions are server-side, random, and regenerated after login to prevent
  fixation. They expire by absolute and idle limits and are invalidated on logout
  and password change.
- Session cookies are `HttpOnly`, `SameSite=Lax` by default, `Path=/`, and
  `Secure` on HTTPS or in production.
- API tokens and password-reset tokens are stored hashed. Reset tokens are
  single-use and expiring.

### Authorization

- Authorization is deny-by-default.
- RBAC permissions, gates, and resource policies are explicit.
- Policies are authoritative for their resource.
- Authorization middleware checks rules before protected handlers.
- Superuser bypass must be configured explicitly and should be audited.

### Web security

- CSRF is session-backed and enabled by default for cookie-authenticated unsafe
  methods. Exempt only endpoints with independent authentication.
- CORS requires explicit origins. Wildcard origin plus credentials is rejected.
- Security headers include nosniff, frame denial, referrer policy, permissions
  policy, CSP, and HSTS on HTTPS.
- Trusted hosts and trusted proxies are opt-in and must be configured for the
  deployment.
- Redirects are validated; protocol-relative and dangerous schemes are rejected.
- Request body, timeout, and concurrency limits are configurable.

### Data access

- The query builder requires SQLAlchemy expressions and parameterized values.
- Raw predicate strings are rejected.
- Identifiers are accepted only through controlled mapped-column helpers.
- `Model.to_dict()` exposes mapped columns, not implicit relationships.
- API resources expose only explicitly declared fields and reject sensitive
  names.
- Sessions never cross requests or concurrent tasks.

### Files

- Local storage keys are relative and confined to the configured root.
- Empty, `.`, and `..` segments are rejected.
- Upload limits are enforced.
- Writes use temporary files and atomic replacement where supported.
- S3 access control remains the responsibility of the bucket policy.

### Logging and errors

- Production forces debug off.
- Unhandled errors return a generic 500 response.
- Logs and diagnostics redact authorization headers, cookies, tokens, passwords,
  session values, and URL passwords.
- Audit events never contain raw credentials.

## Known limitations

- OAuth2/OIDC/SAML/MFA/SSO and mail delivery are out of scope.
- CSRF does not parse multipart bodies; use the CSRF header for file uploads.
- Login CSRF is not separately protected for a first request without a session.
- In-memory sessions, rate limits, reset tokens, cache, queues, and scheduler locks
  are process-local. Use Redis or another shared adapter for multi-process
  deployments.
- Redis, S3, PostgreSQL, and MySQL are not live-certified in this environment.
- No formal penetration test or independent security audit has been performed.
- Automated scanners do not establish the absence of vulnerabilities.

## Review checklist

Use the full [security checklist](checklist.md) and
[production checklist](production-checklist.md) before deployment.

# Changelog

All notable changes to Klyro are documented here. The project follows semantic
versioning for its installable distributions.

## 0.5.1 — Security and authentication

This release completes the requested v0.4.0 security scope on top of the existing
v0.5.0 infrastructure work.

### Added

- New `klyro-security` distribution with authentication managers, guards, and a
  model-agnostic `UserProvider`; `DatabaseUserProvider` and an in-memory provider
  are included.
- Argon2id password hashing/verification in worker threads, transparent rehash,
  dummy verification for unknown identifiers, and login rate limiting.
- Session authentication with server-side sessions, fixation-safe regeneration,
  absolute/idle expiration, invalidation, secure cookie defaults, and memory/Redis
  storage adapters.
- Hashed API bearer tokens with expiry, revocation, per-user revocation, last-use
  tracking, and memory/database stores.
- Password reset with hashed random tokens, expiration, single-use consumption,
  rate limiting, notifier abstraction, session/API-token invalidation, and
  enumeration-resistant request handling.
- Deny-by-default RBAC with roles, permissions, memory/database stores, gates,
  policies, superuser permission support, and authorization middleware.
- CSRF protection, explicit-origin CORS, security headers, trusted host/proxy
  handling, safe redirect validation, memory/Redis rate limiting, and login
  brute-force protection.
- Security audit events integrated with `klyro-infrastructure` events.
- CLI generators `make:auth` and `make:policy`; existing `make:middleware`
  supports the requested `AuthMiddleware` generator.
- Authentication, authorization, web-security, and security-plan documentation.

### Changed

- Workspace, core, CLI, database, infrastructure, security, and generated-project
  metadata now report version `0.5.1`.
- Generated projects depend on `klyro-security` and include its local workspace
  source during source-checkout development.
- README, architecture, configuration, CLI, and provider documentation now cover
  the security layer.

### Compatibility

- v0.1.0–v0.3.0 kernel, controller, provider, configuration, environment,
  database, ORM, migration, seeding, and CLI APIs remain available.
- v0.5.0 infrastructure APIs remain available. Security is additive; applications
  that do not register `SecurityServiceProvider` retain their previous behavior.

### Verification

- Full pytest suite, Ruff, Ruff format check, and strict mypy pass.
- Bandit reports no unresolved findings.
- pip-audit reports no known vulnerabilities; local workspace distributions are
  not published on PyPI and are reported as unauditable.
- Redis, S3/MinIO, PostgreSQL, and MySQL live services were not available in this
  environment. Optional tests skip and are not claimed as certified.
- Argon2id, in-memory sessions/tokens/RBAC/reset, SQLite-backed user/token/RBAC,
  CSRF, CORS, headers, rate limiting, and audit events are covered by the default
  suite. No production security certification is claimed.

## 0.5.0 — Enterprise infrastructure

### Added

- New `klyro-infrastructure` distribution with async cache, queue, events,
  storage, scheduler, and observability services.
- Cache stores for memory, Redis, and explicit no-op operation, with TTL,
  namespaces, invalidation, increments, JSON serialization, and health checks.
- Background jobs, a duplicate-safe job registry, in-memory and Redis/arq queue
  backends, delays, retries, timeouts, failed-job inspection/retry/flush, and
  graceful worker shutdown.
- Async event dispatcher with sync/async listeners, priority ordering,
  subscribers, package discovery, error policies, and queued listeners.
- Local filesystem and S3-compatible storage with streaming, upload limits,
  presigned URLs, atomic local writes, and path traversal protection.
- Interval, daily, weekly, and monthly schedules with timezone support,
  APScheduler runtime, overlap prevention, memory/Redis locks, and failure
  reporting.
- JSON log formatting, request/correlation ID contexts and middleware, metrics,
  health/readiness registry, database-pool/queue metrics, error reporter hooks,
  and optional OpenTelemetry tracing.
- `InfrastructureServiceProvider` with container registration, startup
  validation, health checks, and deterministic shutdown cleanup.
- CLI commands: `cache:clear`, `queue:work`, `queue:failed`, `queue:retry`,
  `queue:flush`, `schedule:run`, and `schedule:list`.
- Generated applications now register infrastructure services, ship cache/queue/
  storage/scheduler/observability configuration, and expose `app/schedules.py`.
- Optional live Redis/S3 tests gated by explicit environment configuration.

### Changed

- Workspace, core, CLI, database, infrastructure, and generated-project metadata
  now report version `0.5.0`.
- The generated project depends on `klyro-infrastructure` and uses local
  workspace sources for all Klyro packages during source-checkout development.
- Architecture, configuration, CLI, provider, and infrastructure documentation
  were updated, and a v0.5.0 implementation plan was added.

### Compatibility

- v0.1.0–v0.3.0 kernel, controller, provider, configuration, environment,
  database, ORM, migration, seeding, and CLI APIs remain available.
- Infrastructure is additive. Applications that do not register
  `InfrastructureServiceProvider` retain their previous behavior.
- Existing generated projects are not rewritten.

### Verification

- Full pytest suite, Ruff, Ruff format check, and strict mypy pass.
- Bandit reports no unresolved findings. Four intentional patterns (trusted local
  config execution, deterministic factory randomness, and two defensive
  exception-skipping loops) are documented with scoped `nosec` annotations.
- pip-audit reports no known vulnerabilities; local workspace distributions are
  not published on PyPI and are reported as unauditable.
- Redis, S3/MinIO, PostgreSQL, and MySQL live services were not available in this
  environment. Their optional tests skip and are not claimed as certified.
- In-memory cache/queue, local storage, memory scheduler locks, and observability
  are certified by the default suite.

## 0.3.0 — Database engine and ORM

- Async SQLAlchemy 2.x connection manager with named connections and health
  checks.
- Declarative models, query builder, relationships, eager loading, sessions,
  transactions, and savepoints.
- Schema builder, Alembic migrations, seeders, factories, and database CLI
  commands.
- SQLite is certified by the default suite; PostgreSQL/MySQL tests are opt-in.

## 0.2.0 — Application architecture

- Controllers, services, middleware, providers, dependency injection, and
  configuration/environment layering.
- CLI generators, route listing, isolated command registry, and testing helpers.

## 0.1.0 — ASGI kernel

- ASGI application, routing, HTTP request/response primitives, middleware
  contracts, exception handling, and the initial project skeleton.

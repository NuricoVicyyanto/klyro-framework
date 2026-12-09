# Changelog

All notable changes to Klyro are documented here. The project follows semantic
versioning for its installable distributions.

## 1.1.0 - Unreleased

### Added

- `klyro doctor --json` emits a stable machine-readable report with `exit_code`
  and a `checks` array.
- `klyro route:list --json` emits the application path, route count, and route
  metadata for CI and tooling integrations.

### Fixed

- `klyro install` now falls back to installing the project dependency list from
  `pyproject.toml` when `uv` is unavailable. The previous editable-install
  fallback failed for generated applications with a flat layout.
- Pytest adds the repository root to `pythonpath`, so integration tests can
  import the `examples` package when run as a console script in CI.

## 1.0.0 — Stable release

### Added

- `klyro install` command, completing the documented
  `new → install → serve` workflow. It uses `uv sync` when available and falls
  back to `pip install -e .`; it supports `--no-dev`, `--frozen`, and `--dry-run`.
- Backward compatibility and deprecation policies with public-API compatibility
  tests.
- Security model and production security checklist.
- Full application-lifecycle integration coverage across configuration,
  providers, DI, views, sessions, authentication, authorization, database,
  cache, events, queue, responses, exceptions, health, and shutdown.
- Bounded-concurrency load test and reference-application tests.
- Reference applications: hello world, REST API, full-stack Jinja2, and
  background jobs.
- Generated-project documentation structure covering getting started,
  fundamentals, routing, controllers, middleware, DI, configuration, database,
  migrations, authentication, authorization, cache, queues, events, storage,
  scheduling, views, frontend, API, testing, performance, deployment, security,
  observability, plugins, upgrade, troubleshooting, and API reference.
- Root `RELEASE_NOTES.md`, `UPGRADE.md`, and updated `SECURITY.md`.
- Documentation link check and coverage threshold enforcement.

### Changed

- All nine distributions, workspace metadata, runtime version constants, and
  generated projects report version `1.0.0`.
- Package classifiers now declare `Development Status :: 5 - Production/Stable`.
- Generated projects install dependencies with `klyro install` and use
  `>=1.0.0,<2.0.0` Klyro dependency bounds.
- CI enforces an 80% measured coverage floor; critical-path expectations are
  documented separately.

### Compatibility

- v0.1–v0.9 documented public APIs remain available; no removals or renames.
- No new deprecations.
- Additive CLI command, documentation, tests, and reference applications.
- Optional Redis/PostgreSQL/MySQL/S3 live certification remains outstanding and
  documented.

### Verification

- Full suite: **448 passed, 9 skipped**.
- Source coverage: **84.38%** (test files excluded); CI floor **80%**.
- Ruff lint/format and strict mypy pass.
- Bandit reports no unresolved findings.
- pip-audit reports no known vulnerabilities for audited dependencies.
- All nine wheel/sdist pairs build and pass `twine check`.
- Clean virtual-environment install succeeds for all wheels; `klyro --version`
  reports `1.0.0`.
- Generated project created from the workspace installs with `klyro install`,
  imports, lists routes, passes 13 tests, and passes `config:check`/`doctor`.
- PostgreSQL/MySQL/Redis/S3 live services were not available; optional tests skip
  and are not claimed as certified.
- No PyPI publication or git tag was performed.

## 0.9.0 — Performance, scalability, and production hardening

### Added

- Reproducible component benchmark suite (`benchmarks/run.py`) with environment
  metadata, throughput, mean/p50/p95/p99 latency, optional peak memory, stored
  baselines, and machine-readable regression comparison.
- `klyro benchmark` CLI command with `--iterations`, `--output`, `--json`, and
  `--compare` options.
- Request limits: `server.max_body_size` (`413`), `server.request_timeout`
  (`504`), and optional `server.max_concurrent_requests`.
- Queue `worker_concurrency`, `max_queue_size` backpressure, per-job
  `idempotency_key`/`QueueManager.dispatch(..., idempotency_key=...)`,
  exponential retry backoff, maximum retry delay, and jitter.
- `FailoverCache` and `CacheConfig(fallback=...)` for explicit cache failover.
- `config:check --strict` and `doctor --production` production validation covering
  environment, debug mode, application key, CSRF, rate limits, trusted hosts,
  CORS credentials, session cookie flags, shared-state warnings, database
  configuration, storage defaults, and observability logging/middleware.
- Generated projects expose registered `/health/ready` and `/health/live` routes
  alongside `/health`, and configure request limits and `APP_KEY` scaffolding.
- Documentation for performance, scalability, production configuration,
  observability, deployment, compatibility, security review, upgrades, and v1.0
  readiness.
- Cancellation and backpressure tests for request slots and queue saturation.

### Changed

- Router static matching uses an index while preserving registration order for
  static/dynamic conflicts. Local static matching improved from roughly 47k to
  over 600k ops/s; ASGI static requests improved modestly.
- Queue retries now use exponential backoff with jitter by default. Set
  `retry_backoff=False` to retain fixed-delay behavior.
- Existing applications keep unlimited/disabled request limits unless configured;
  new generated projects set a 16 MiB body limit and 30-second timeout.
- Workspace and all nine distributions now report version `0.9.0`.
- Deployment and release documentation moved to `docs/deployment/` and
  `docs/release/`.

### Compatibility

- v0.1.0–v0.8.0 public APIs remain available; no removals or renames.
- Request limits, queue options, cache failover, diagnostics, benchmarks, and
  health helpers are additive.
- No custom HTTP server, ORM, test runner, debugger, APM backend, or JavaScript
  bundler is added.
- In-memory cache/queue/session/rate-limit/scheduler state remains process-local.

### Verification

- Full pytest suite: **432 passed, 9 skipped**.
- Measured coverage: **84%** across all package source trees.
- Ruff, Ruff format, and strict mypy pass.
- Bandit reports no unresolved findings.
- pip-audit reports no known vulnerabilities; local workspace distributions are
  not on PyPI and are reported as unauditable.
- Wheel/sdist builds and `twine check` succeed for all nine distributions.
- PostgreSQL/MySQL/Redis/S3 live services were not available; optional tests skip
  and are not claimed as certified.
- Benchmark results are local component measurements, not comparative framework
  claims.

## 0.8.0 — Testing, debugging, and developer tooling

### Added

- New `klyro-testing` distribution with an in-process ASGI `TestClient` for GET,
  POST, PUT, PATCH, DELETE, JSON, forms, file uploads, headers, cookies, auth,
  redirects, lifecycle, concurrency, and response assertions.
- `KlyroTestCase`, optional pytest fixtures, `running_app()`, and temporary
  dependency overrides that restore prior container bindings.
- Safe database test harness with SQLite defaults, destructive-operation guards,
  create/drop/refresh, migrations, seeders, and rollback-only transaction scopes.
- Faker-backed factories extending the existing Klyro ORM factory, with
  deterministic seeds, states, sequences, batch creation, and many-to-one
  relationship helpers.
- Redacted request/config/header snapshots, URL credential masking, exception
  formatting, route/middleware/container inspection, and development-only debug
  middleware.
- Opt-in request profiling with duration, SQL query count, slow queries, N+1
  signals, memory, job timing, metrics integration, and `Server-Timing`.
- CLI commands `test`, `doctor`, `config:check`, `db:check`, `debug:routes`, and
  `debug:config` with actionable, redacted output and exit codes.
- GitHub Actions workflows for quality/security, tests with coverage, and package
  builds.
- Documentation for testing, debugging, profiling, quality/CI, and the v0.8 scope.

### Changed

- Core container adds temporary overrides and binding-name diagnostics; the
  application exposes middleware/started/stopped inspection properties.
- Workspace and all nine distributions now report version `0.8.0`.
- Generated projects include `klyro-testing`, pytest-cov, and Hypothesis in their
  development toolchain.

### Compatibility

- v0.1.0–v0.7.0 public APIs remain available.
- Testing/introspection APIs are additive. Existing applications and generated
  projects are not rewritten.
- No custom test runner, debugger, APM backend, or JavaScript bundler is added.

### Verification

- Full pytest suite: **419 passed, 9 skipped**.
- Measured coverage: **84%** across all package source trees.
- Ruff, Ruff format, and strict mypy pass.
- Bandit reports no unresolved findings.
- pip-audit reports no known vulnerabilities; local workspace distributions are
  not on PyPI and are reported as unauditable.
- Wheel/sdist builds succeed for all nine distributions.
- PostgreSQL/MySQL/Redis/S3 live services were not available; optional tests skip
  and are not claimed as certified.

## 0.7.0 — API and frontend integration

### Added

- New `klyro-api` distribution with explicit API resources, nested resources,
  collections, computed/conditional fields, and sensitive-field rejection.
- Offset pagination with total/page/per-page metadata and first/prev/next/last
  links; signed deterministic cursor pagination with tamper-safe keyset tokens.
- OpenAPI 3.1 generation from Klyro routes and Pydantic request/response models,
  including nested schemas, path parameters, error/validation responses,
  bearer/session security schemes, Swagger UI, and ReDoc.
- New `klyro-vite` distribution with Vite dev-server URLs, HMR client, React
  refresh preamble, production manifest parsing, CSS/JS entries, modulepreload
  hints, and content-hashed asset URLs.
- HTMX helpers in `klyro-view`: request detection, partial/full rendering,
  response headers, validation error responses, and optional middleware state.
- Alpine.js optional helpers for script tags and JSON `x-data` values.
- CLI commands `make:resource`, `make:api-controller`, `api:docs`, `assets:dev`,
  and `assets:build --vite`.
- Generated project configs/dependencies for `klyro-api`, `klyro-vite`, and
  `config/vite.py`, plus package scaffolds for resources/API controllers.
- Documentation for Vite, HTMX, Alpine, API resources, pagination, OpenAPI,
  React/Vue integration, deployment, and the v0.7 release scope.

### Changed

- Core routes now carry optional metadata used by API documentation.
- Workspace and all distributions (core, CLI, database, infrastructure, security,
  view, API, Vite) now report version `0.7.0`.
- Generated projects depend on `klyro-api` and `klyro-vite` and resolve their
  local workspace sources during source-checkout development.

### Compatibility

- v0.1.0–v0.6.0 public APIs remain available.
- Route metadata, streaming response support, and URL helpers are additive.
- Existing generated projects are not rewritten; only new projects use the v0.7
  skeleton.
- React, Vue, HTMX, and Alpine are not mandatory dependencies.

### Verification

- Full pytest suite: **402 passed, 9 skipped**.
- Ruff, Ruff format, and strict mypy pass.
- Bandit reports no unresolved findings.
- pip-audit reports no known vulnerabilities; local workspace distributions are
  not on PyPI and are reported as unauditable.
- Wheel/sdist builds succeed for all eight distributions.
- PostgreSQL/MySQL/Redis/S3 live services were not available; optional tests skip
  and are not claimed as certified.
- Vite process/build management is not implemented; only manifest/dev-server
  integration and CLI invocation of the project's Node tooling are provided.

## 0.6.0 — Full-stack views and presentation

### Added

- New `klyro-view` distribution wrapping Jinja2 behind `ViewEngine` and the
  `View` facade, keeping Jinja2 out of `klyro-core`.
- Template lookup, inheritance, layouts, includes, reusable components, filters,
  globals, extensions, configurable directories, development reload, and
  production compiled-template caching.
- Automatic HTML/XML escaping by default and strict-undefined support.
- `HTMLResponse`, `FileResponse`, and ASGI `StreamingResponse` integration.
- Named route URL generation through `Application.url_for()`/`Router.url_for()`
  and template `url()`, `current_route`, and `route_is()` helpers.
- Pydantic-backed `Form`, session old-input/error retention, `Flash` messages,
  and CSRF template integration.
- `AssetManager` with safe path resolution, MIME detection, ETag/cache headers,
  static middleware, content-hash fingerprinting, manifests, and an optional Vite
  manifest/dev-server adapter.
- `ErrorPages` for 400/401/403/404/405/419/422/429/500/503 with HTML/JSON
  negotiation, custom status templates, and production-safe 500 output.
- CLI commands `make:view`, `view:clear`, `assets:build`, and `assets:manifest`.
- Updated generated skeleton: layouts, pages, components, error templates,
  `resources/assets`, `public/`, `config/view.py`, `config/assets.py`,
  `ViewServiceProvider`, and named example routes.
- Documentation for views, assets, forms, configuration, CLI, and architecture.

### Changed

- Workspace and all distributions now report version `0.6.0`.
- Generated projects depend on `klyro-view` and include its local workspace source.
- Core routing adds named URL generation and per-request route metadata.
- Core HTTP adds urlencoded form parsing and streaming response support.

### Compatibility

- v0.1.0–v0.5.1 public APIs remain available.
- Existing generated projects are not rewritten; only new projects use the v0.6
  skeleton.
- `ViewServiceProvider` and view/assets configuration are additive.
- API/JSON error responses remain JSON; HTML error pages are used only when the
  request explicitly accepts `text/html`.

### Verification

- Full pytest suite: **383 passed, 9 skipped**.
- Ruff, Ruff format, and strict mypy pass.
- Bandit reports no unresolved findings.
- pip-audit reports no known vulnerabilities; local workspace distributions are
  not on PyPI and are reported as unauditable.
- Wheel/sdist builds succeed for core, CLI, database, infrastructure, security,
  and view packages.
- PostgreSQL/MySQL/Redis/S3 live services were not available; optional tests skip
  and are not claimed as certified.
- Vite process/build management is not implemented; only manifest/dev-server URL
  integration is provided.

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

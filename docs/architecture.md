# Klyro Architecture — v0.5.1

## 1. Goals

Klyro is an independent, modular, enterprise-oriented Python web framework with a
convention-driven developer experience. It is built on ASGI and mature Python
infrastructure rather than reimplementing low-level technology.

Version 0.5.1 builds on the v0.3.0 application and database architecture with:

- async cache stores with TTL, namespaces, and atomic increments;
- background jobs, workers, retries, delays, timeouts, and failed-job tooling;
- async event listeners, subscribers, discovery, and queued listeners;
- local and S3-compatible storage with streaming and safe path handling;
- interval/daily/weekly/monthly schedules with overlap prevention and locks;
- structured logging, request/correlation IDs, metrics, health checks, error
  reporting, and optional OpenTelemetry tracing;
- explicit infrastructure provider lifecycle and CLI operations;
- the v0.4 security scope: Argon2id authentication, sessions, hashed API tokens,
  password reset, deny-by-default RBAC/policies, CSRF, CORS, rate limiting,
  security headers, trusted hosts/proxies, and audit events.

Deliberate non-goals: OAuth2/OIDC/SAML/MFA/SSO, a mail server, frontend/template
engines, WebSockets, database replication, Kubernetes orchestration, and a custom
queue broker. Database ORM/migrations remain in `klyro-database`; infrastructure
lives in `klyro-infrastructure`; security lives in `klyro-security`.

## 2. Package Boundaries

```
klyro-framework/                    uv workspace (development only)
├── packages/
│   ├── klyro-core/                 distribution: klyro-core, import: klyro
│   │   └── src/klyro/
│   │       ├── asgi/               ASGI protocol types
│   │       ├── http/               Request, Response, RedirectResponse, headers
│   │       ├── routing/            Router, Route, path compilation
│   │       ├── middleware/         Middleware protocol and next-handler types
│   │       ├── application.py      Kernel, lifecycle, providers, controllers
│   │       ├── config.py           Immutable dotted Config
│   │       ├── config_loader.py    Namespaced config module loader
│   │       ├── environment.py      Profiles, layered .env loading, access
│   │       ├── secrets.py          Secret wrapper and secret-name detection
│   │       ├── container.py        Dependency container
│   │       ├── controllers.py      Controller base and conventions
│   │       ├── services.py         Service convention marker
│   │       ├── providers.py        ServiceProvider, discovery, ordering
│   │       └── exceptions.py       Framework exception hierarchy
│   ├── klyro-cli/                  distribution: klyro-cli, import: klyro_cli
│   │   └── src/klyro_cli/
│   │       ├── commands/           new, serve, route:list, make:*, migrate, db:seed
│   │       ├── generators.py       Naming, project discovery, safe rendering
│   │       ├── registry.py         Duplicate-safe command registry
│   │       ├── testing.py          CLI invocation test utility
│   │       ├── loader.py           Application import/discovery
│   │       ├── project.py          Project skeleton generation
│   │       └── templates/          Project and generator templates
│   └── klyro-database/             distribution: klyro-database, import: klyro_database
│       └── src/klyro_database/
│           ├── config.py           Pydantic database settings
│           ├── drivers.py          URL normalization and driver validation
│           ├── connection.py       Async engine manager and health checks
│           ├── session.py          Explicit session/transaction wrapper
│           ├── model.py            SQLAlchemy declarative base and Model
│           ├── query.py            Parameterized query builder
│           ├── relationships.py    Relationship helpers and load strategies
│           ├── schema.py           Async schema builder via Alembic operations
│           ├── migrations.py       Programmatic Alembic integration
│           ├── seeders.py          Seeder discovery/execution
│           ├── factories.py        Deterministic factories
│           ├── provider.py         Application database lifecycle provider
│           └── templates/          Async Alembic environment templates
│   ├── klyro-infrastructure/       distribution: klyro-infrastructure
│   │   └── src/klyro_infrastructure/
│   │       ├── cache.py            Memory, Redis, null stores and namespaces
│   │       ├── queue.py            Jobs, workers, failed-job tooling
│   │       ├── events.py           Listeners, subscribers, queued events
│   │       ├── storage.py          Local and S3-compatible disks
│   │       ├── scheduler.py        Triggers, runner, memory/Redis locks
│   │       ├── observability.py    Logging, metrics, health, tracing, middleware
│   │       ├── config.py           Pydantic infrastructure settings
│   │       ├── provider.py         Container registration and lifecycle
│   │       └── exceptions.py       Infrastructure exception hierarchy
│   └── klyro-security/             distribution: klyro-security
│       └── src/klyro_security/
│           ├── auth.py             Guards, authentication manager, Auth facade
│           ├── passwords.py        Argon2id hashing off the event loop
│           ├── sessions.py         Memory/Redis session stores and cookies
│           ├── tokens.py           Hashed API tokens and revocation
│           ├── authorization.py    RBAC stores, gates, policies
│           ├── reset.py            Password reset lifecycle
│           ├── middleware.py       Session/auth/CSRF/CORS/headers/rate middleware
│           ├── rate_limit.py       Memory/Redis fixed-window limiters
│           ├── events.py           Security audit events
│           ├── models.py           API token and RBAC SQLAlchemy models
│           └── provider.py         Security service registration and lifecycle
├── tests/integration/              Cross-package and acceptance tests
├── docs/                           Architecture and developer guides
├── pyproject.toml                  Workspace, shared dev tooling
└── README.md
```

### Dependency direction

```
klyro-cli ──> klyro-core ──> ASGI protocol (types only)
     │            │
     │            ├──> pydantic (request/config validation)
     │            ├──> python-dotenv (environment files)
     │            └──> Python standard library
     │
     ├──> klyro-database ──> SQLAlchemy 2.x async + Alembic
     │                        ├──> aiosqlite (base SQLite)
     │                        ├──> asyncpg (optional PostgreSQL)
     │                        └──> aiomysql (optional MySQL)
     ├──> klyro-infrastructure ──> aiofiles, APScheduler, Pydantic
     │                            ├──> redis (optional cache/locks)
     │                            ├──> arq (optional Redis queue)
     │                            ├──> aioboto3 (optional S3 storage)
     │                            └──> OpenTelemetry (optional tracing)
     ├──> klyro-security ──> argon2-cffi, Pydantic, SQLAlchemy
     │                       ├──> klyro-database (generic user/token/RBAC providers)
     │                       ├──> klyro-infrastructure (audit events)
     │                       └──> redis (optional sessions/rate limits/reset tokens)
     ├──> uvicorn (development server)
     └──> click (CLI)
```

`klyro-core` never imports SQLAlchemy, Alembic, Redis, APScheduler, aioboto3, or
a database driver. `klyro-infrastructure` depends on the core contracts but never
imports application business logic. HTTP abstractions never import a server
implementation. `Application` remains a plain ASGI callable.

## 3. Application Kernel

- Each application owns config, container, router, middleware, lifecycle hooks,
  exception handlers, providers, and environment.
- All instances are independent; no global mutable application state.
- `start()` runs startup hooks then boots providers in topological order.
- `shutdown()` runs shutdown hooks in reverse order then closes the container.
- Startup failure triggers cleanup and stops the application.
- Production environments force `debug=False`.
- `handle_request()` remains a deterministic embedding/testing boundary.
- ASGI `lifespan` maps to the same lifecycle.

## 4. Controllers, Services, Providers

- Controllers subclass `Controller`, are resolved once at registration through
  the existing container, and use handler injection for `Request`, path
  parameters, services, and defaults.
- Conventional actions: `index`, `show`, `store`, `update`, `destroy`; explicit
  actions use `controller_action`.
- JSON/text/redirect/no-content helpers are response convenience methods only.
- `Service` is an optional marker. `Application.register_service` delegates to
  the existing container; no second DI system exists.
- `ServiceProvider.register()` is synchronous and immediate.
- `ServiceProvider.boot()` may be sync/async, runs once after startup hooks, and
  is ordered by declared provider dependencies.
- Duplicate providers, missing dependencies, and dependency cycles raise explicit
  errors.
- Provider discovery is deterministic and package-based.

## 5. Configuration and Environment

- Config files are namespaced by file stem.
- `ENVIRONMENTS` provides deep profile overlays.
- Configuration loading is deterministic and cached per loader instance.
- Required key/type validation is available.
- Config is immutable; lookups return defensive copies.
- Secret-named values are masked in repr/redacted output.
- Environment precedence: process env > `.env.{profile}` > `.env`.
- Environment objects are snapshots; applying to `os.environ` is explicit.
- Profiles: development, testing, production.
- Generated applications apply the environment before loading config.

## 6. HTTP and Exceptions

- Existing Request/Response/JSON/Text/Redirect APIs remain.
- HTTP exceptions produce consistent JSON `{"detail": ...}` responses.
- Custom exception handlers are selected by exception MRO.
- Unhandled errors log server-side and return a generic 500 in production.
- Application/controller/provider/database exceptions have explicit public types.

## 7. Database Layer

### Connections

- `DatabaseConfig`/`ConnectionConfig` validate named async connections.
- A flat v0.2 database mapping with `url` remains supported.
- Supported URL families normalize to async drivers:
  `sqlite+aiosqlite`, `postgresql+asyncpg`, `mysql+aiomysql`.
- Sync-only/unsupported driver names fail explicitly.
- Missing optional driver modules fail with an install hint.
- Engines are lazy and instance-local; pools use pre-ping and configured sizing.
- SQLite enables foreign keys, busy timeout, and WAL.
- Health checks run `SELECT 1`.
- `DatabaseServiceProvider` registers one manager instance and closes all engines
  via an async shutdown hook.
- Sessions are never registered as container singletons.

### ORM and queries

- `Base` is the shared SQLAlchemy declarative base.
- `Model` adds integer `id` and UTC `created_at`/`updated_at`.
- Mapping, constraints, nullable fields, indexes, defaults, and foreign keys use
  SQLAlchemy directly.
- `to_dict()` serializes mapped columns only; no implicit relationship loading.
- Relationship helpers (`belongs_to`, `has_one`, `has_many`, `many_to_many`)
  wrap SQLAlchemy relationships and default to `selectin` loading.
- Query-builder predicates require SQLAlchemy expressions; values are
  parameterized. Raw predicate strings are rejected.
- String identifiers are accepted only for mapped columns in controlled helpers.
- Writes flush, never commit implicitly.
- Projection return behavior is documented: model list, scalar list, or row list.
- Pool exhaustion maps to `PoolExhaustedError`; constraint violations map to
  `ConstraintError`.

### Transactions

- `manager.session()` creates an isolated `AsyncSession`; close rolls back
  uncommitted work.
- `manager.transaction()` commits on success and rolls back on failure.
- `DatabaseSession` exposes begin/commit/rollback and nested savepoint contexts.
- Invalid transaction states raise `TransactionError`.
- No session crosses requests or concurrent tasks.

### Schema and migrations

- `SchemaBuilder` translates table/column/index/foreign-key/unique operations
  through SQLAlchemy and Alembic operations.
- SQLite alterations use Alembic batch mode where required.
- Alembic is driven programmatically with an async `env.py`.
- Migration environment is initialized on demand under `database/migrations`.
- Model autogeneration imports every module under `app.models`.
- `migrate:status` reports current revision and script head.
- Rollback, reset, and fresh are destructive: confirmation is required;
  `--force` is the non-interactive approval flag. Production destructive
  migrations require `--force`.
- Migration failures include operation context and redact password values.

### Seeders and factories

- `DatabaseSeeder` receives an explicit session.
- Discovery and execution are deterministic; a run shares one transaction.
- `SeederRunner` rolls back all work when a seeder fails.
- `Factory` provides deterministic sequences, seeded randomness, overrides,
  batch counts, `make()`, and async `create()`.

## 8. Infrastructure

- `klyro-infrastructure` owns cache, queue, events, storage, scheduler, and
  observability adapters. Core remains free of these dependencies.
- `InfrastructureServiceProvider` creates instance-local managers, registers
  them in the container, starts resources during boot, and closes them on
  shutdown in reverse dependency order.
- Cache values are JSON-serialized, namespaced, and support TTL, existence,
  deletion, namespace clearing, and atomic increments. In-memory stores use an
  `asyncio` lock.
- Queue payloads are JSON only. `JobRegistry` rejects unregistered job keys.
  Workers enforce retries, delays, timeouts, failed-job storage, retry/flush, and
  graceful stop. No request, session, or ORM objects cross a job boundary.
- Events are instance-local. Listeners may be sync or async, ordered by priority,
  discovered from packages, or routed through the queue. Queued listeners
  serialize the event payload and never capture live objects.
- Storage keys are confined to the configured local root with traversal checks.
  Byte/stream uploads enforce limits and use temporary files for atomic writes.
  S3-compatible disks return presigned URLs and leave access control to the
  bucket.
- Scheduler tasks use APScheduler triggers with explicit timezones. Overlap is
  prevented by `max_instances=1`, coalescing, and an in-memory or Redis lock.
  Failures are logged/reported without stopping other schedules.
- Observability adds request/correlation IDs, structured JSON logs, validated
  metric names/labels, health/readiness callbacks, error reporting, and optional
  OpenTelemetry tracing. Default tracing is a no-op.
- Redis, S3, and OpenTelemetry adapters are optional. The default suite certifies
  in-memory/local behavior only; live services are never assumed to be available.

## 9. Security

- `klyro-security` owns authentication, sessions, API tokens, password reset,
  RBAC, policies, and web-security middleware. The core kernel stays free of
  Argon2, SQLAlchemy, Redis, and application User models.
- `SecurityServiceProvider` registers authentication/session/token/RBAC/reset
  services, installs configurable middleware, and closes shared stores on
  shutdown. A custom `UserProvider` or configured dotted User model bridges the
  application ORM without hard-coded columns.
- Argon2id hashing and verification run in worker threads. Password checks use a
  dummy hash for unknown identifiers to reduce timing differences.
- Sessions are server-side, random, regenerated after login, expire by absolute
  and idle limits, and are invalidated on logout/password change. Cookies are
  HttpOnly, SameSite=Lax by default, and Secure on HTTPS or in production.
- API and password-reset tokens are random; only SHA-256 hashes are stored.
  API tokens support expiry, per-user revocation, and last-use tracking.
- Authorization is deny-by-default. Permissions come from RBAC roles; gates and
  resource policies may grant or deny explicitly. Policies are authoritative for
  their resource. Authorization middleware checks rules before route handlers.
- CSRF is session-backed and enabled by default. CORS requires explicit origins
  and rejects wildcard plus credentials. Rate limiting uses a shared-store
  abstraction. Security headers, trusted hosts, trusted proxies, safe redirects,
  and login brute-force limits are included.
- Security audit events use the infrastructure dispatcher and never contain
  passwords, raw tokens, session identifiers, or cookie values.
- OAuth2/OIDC/SAML/MFA/SSO and mail delivery are explicitly out of scope.
  In-memory stores are process-local; database token/RBAC tables require
  application migrations. No production security certification is claimed.

## 10. CLI

- `CommandRegistry` remains instance-local and duplicate-safe.
- `build_cli(registry)` creates isolated command sets for tests/embedders.
- `klyro_cli.testing.invoke_cli` restores the working directory.
- Generators locate the nearest Klyro project, validate names, compile source
  before writing, protect existing files, and require `--force` to overwrite.
- Database commands load the application to resolve configuration, environment,
  and connection settings.
- `make:model` writes models under `app/models`.
- `make:migration` autogenerates by default; `--no-autogenerate` creates an empty
  revision.
- `make:policy` writes deny-by-default policy classes under `app/policies`.
- `make:auth` writes `config/security.py`, a User model, an auth provider, and a
  User policy; every file is protected unless `--force` is supplied.
- Migration commands preserve existing exit-code and error-reporting conventions.
- Infrastructure commands load the application and resolve registered services:
  `cache:clear`, `queue:work`, `queue:failed`, `queue:retry`, `queue:flush`,
  `schedule:run`, and `schedule:list`.
- `queue:work` handles process signals and closes the application on exit;
  `schedule:run` runs without an HTTP server.

## 11. Generator Conventions

| Generator | Directory | Suffix |
| --- | --- | --- |
| controller | `app/controllers` | `Controller` |
| service | `app/services` | `Service` |
| middleware | `app/middleware` | `Middleware` |
| provider | `app/providers` | `ServiceProvider` |
| exception | `app/exceptions` | `Exception` |
| model | `app/models` | none |
| policy | `app/policies` | `Policy` |
| auth scaffold | `config`, `app/models`, `app/providers`, `app/policies` | fixed names |

Names accept snake_case, kebab-case, or PascalCase. Existing suffixes are not
duplicated. Alembic revision files are excluded from generated-project Ruff
checks; migration `env.py` is checked.

## 12. Testing Strategy

- Core/CLI unit tests cover existing v0.1/v0.2 contracts.
- Database unit/integration tests cover:
  - config/driver validation and secret redaction;
  - connection manager, multiple connections, health, pools, exhaustion;
  - CRUD, filters, projections, ordering, pagination, safe identifiers;
  - relationships and eager loading;
  - sessions, transactions, savepoints, closed-state errors, concurrency;
  - schema create/alter/drop/index/foreign-key/unique operations;
  - migrations, status, rollback, reset, fresh, safety guards;
  - seeder discovery/execution/rollback and deterministic factories;
  - app provider lifecycle and request-session isolation.
- Infrastructure tests cover:
  - cache TTL, namespaces, invalidation, increments, and serialization errors;
  - job dispatch, retries, delays, timeouts, failures, and worker shutdown;
  - event ordering, errors, queued listeners, subscribers, and discovery;
  - local storage CRUD, streams, upload limits, and path traversal rejection;
  - scheduler triggers, runtime, failures, and overlap prevention;
  - JSON logging, correlation contexts, metrics, health, and middleware;
  - provider registration, health checks, and shutdown cleanup.
- Security tests cover:
  - Argon2id hashing/verification/rehash and event-loop responsiveness;
  - login success/failure, inactive users, brute-force limits, and logout;
  - session lifecycle, fixation protection, expiration, idle timeout, cookie
    flags, invalidation, and concurrency;
  - hashed API tokens, expiry, revocation, and per-user revocation;
  - password reset hashing, single use, invalidation, enumeration resistance,
    rate limiting, and password changes;
  - RBAC, gates, policies, deny-by-default, and authorization middleware bypasses;
  - CSRF, CORS/preflight, rate limiting, security headers, trusted hosts/proxies,
    safe redirects, and provider/ORM integration.
- Optional PostgreSQL/MySQL/Redis/S3 tests run only with explicit service URLs or
  bucket settings; otherwise they skip.
- Generated-project acceptance covers model/migration/migrate/seed/rollback/
  fresh/quality gates and infrastructure service registration.
- Live Uvicorn acceptance verifies controller routes and middleware.

Tooling gates: Ruff, Ruff format check, strict mypy, pytest, Bandit, and
pip-audit (local workspace distributions are not on PyPI and are reported as
unauditable by pip-audit).

## 13. Database Compatibility Claims

| Driver | URL | Status |
| --- | --- | --- |
| SQLite | `sqlite+aiosqlite:///...` | Certified by default suite |
| PostgreSQL | `postgresql+asyncpg://...` | Implemented; opt-in test; not certified without a live service |
| MySQL | `mysql+aiomysql://...` | Implemented; opt-in test; not certified without a live service |

No Docker is required. See
[database-compatibility.md](database-compatibility.md).

## 14. Backward Compatibility

- v0.1.0, v0.2.0, and v0.3.0 constructors, methods, route registration, handler
  injection, controller/provider/config/environment behavior, database APIs, and
  CLI commands remain.
- New `Application` parameters are keyword-only additions.
- Flat legacy database config maps to one `default` connection.
- Existing generated v0.2/v0.3 projects are not modified; only new projects use
  the v0.5 skeleton with infrastructure registration and config modules.
- Additive API: database, infrastructure, and security packages; model, policy,
  and auth generators; migration/seeding/infrastructure commands.
- Infrastructure and security config modules are additive. Applications that do
  not register `InfrastructureServiceProvider` or `SecurityServiceProvider` keep
  their existing behavior.

## 15. Acceptance Verification

1. `uv sync` at the workspace root.
2. `uv run klyro new hello-world`.
3. `uv sync` inside the generated project.
4. `uv run klyro serve` responds with a controller-rendered landing page at `/` and JSON at `/api`.
5. `uv run klyro make:model Note` creates `app/models/note.py`.
6. `uv run klyro make:migration create_notes_table` creates an Alembic revision.
7. `uv run klyro migrate` creates the schema; `migrate:status` is current.
8. Seeders run through `db:seed`.
9. Destructive rollback/reset/fresh require approval; production requires
   `--force`.
10. Generated project passes pytest, Ruff, and mypy.
11. Generated project registers infrastructure services; `cache:clear`,
    `queue:work --once`, `queue:failed`, `schedule:list` exit successfully.
12. `make:auth` and `make:policy` create valid files and protect existing files.
13. Authentication, sessions, hashed tokens, password reset, RBAC, policies,
    CSRF, CORS, and rate limits pass their deterministic tests.
14. The full workspace suite passes; PostgreSQL/MySQL/Redis/S3 tests skip unless
    configured.
15. Bandit reports no unresolved findings; pip-audit reports no known
    vulnerabilities for third-party dependencies.

## 16. Related Guides

- [Database configuration](database.md)
- [Models](models.md)
- [Queries](queries.md)
- [Relationships](relationships.md)
- [Migrations](migrations.md)
- [Schema builder](schema.md)
- [Transactions](transactions.md)
- [Seeders and factories](seeders.md)
- [Database compatibility](database-compatibility.md)
- [Controllers](controllers.md)
- [Service providers](providers.md)
- [Configuration](configuration.md)
- [Environment](environment.md)
- [Infrastructure](infrastructure.md)
- [Authentication](authentication.md)
- [Authorization](authorization.md)
- [Web security](web-security.md)
- [CLI reference](cli.md)
- [v0.5.0 infrastructure plan](v0.5.0-plan.md)
- [v0.4 security scope](v0.4.0-security-plan.md)

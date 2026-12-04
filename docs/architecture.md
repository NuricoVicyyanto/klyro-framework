# Klyro Architecture — v0.3.0

## 1. Goals

Klyro is an independent, modular, enterprise-oriented Python web framework with a
convention-driven developer experience. It is built on ASGI and mature Python
infrastructure rather than reimplementing low-level technology.

Version 0.3.0 builds on the v0.2.0 application architecture with:

- async SQLAlchemy 2.x database engines and named connections;
- declarative ORM models, relationships, and serialization;
- a parameterized async query builder;
- explicit sessions, transactions, and nested savepoints;
- a schema builder;
- Alembic migrations with destructive-operation safety;
- seeder discovery and deterministic factories.

Deliberate non-goals: authentication, queues, caching, schedulers, user sessions,
templating, and WebSockets. Database ORM/migrations are now in scope through the
separate `klyro-database` package.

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
     ├──> uvicorn (development server)
     └──> click (CLI)
```

`klyro-core` never imports SQLAlchemy, Alembic, or a database driver. HTTP
abstractions never import a server implementation. `Application` remains a plain
ASGI callable.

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

## 8. CLI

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
- Migration commands preserve existing exit-code and error-reporting conventions.

## 9. Generator Conventions

| Generator | Directory | Suffix |
| --- | --- | --- |
| controller | `app/controllers` | `Controller` |
| service | `app/services` | `Service` |
| middleware | `app/middleware` | `Middleware` |
| provider | `app/providers` | `ServiceProvider` |
| exception | `app/exceptions` | `Exception` |
| model | `app/models` | none |

Names accept snake_case, kebab-case, or PascalCase. Existing suffixes are not
duplicated. Alembic revision files are excluded from generated-project Ruff
checks; migration `env.py` is checked.

## 10. Testing Strategy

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
- Optional PostgreSQL/MySQL tests run only with explicit service URLs; otherwise
  they skip.
- Generated-project acceptance covers model/migration/migrate/seed/rollback/
  fresh/quality gates.
- Live Uvicorn acceptance verifies controller routes and middleware.

Tooling gates: Ruff, Ruff format check, strict mypy, and pytest.

## 11. Database Compatibility Claims

| Driver | URL | Status |
| --- | --- | --- |
| SQLite | `sqlite+aiosqlite:///...` | Certified by default suite |
| PostgreSQL | `postgresql+asyncpg://...` | Implemented; opt-in test; not certified without a live service |
| MySQL | `mysql+aiomysql://...` | Implemented; opt-in test; not certified without a live service |

No Docker is required. See
[database-compatibility.md](database-compatibility.md).

## 12. Backward Compatibility

- v0.1.0 and v0.2.0 constructors, methods, route registration, handler injection,
  controller/provider/config/environment behavior, and CLI commands remain.
- New `Application` parameters are keyword-only additions.
- Flat legacy database config maps to one `default` connection.
- Existing generated v0.2 projects are not modified; only new projects use the
  v0.3 skeleton.
- Additive API: database package, model generator, migration/seeding commands.

## 13. Acceptance Verification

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
11. The full workspace suite passes; PostgreSQL/MySQL tests skip unless configured.

## 14. Related Guides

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
- [CLI reference](cli.md)
- [v0.3.0 implementation plan](v0.3.0-plan.md)

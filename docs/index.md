# Klyro Documentation

Klyro is an independent, modular, async-native Python web framework built on
ASGI. It provides a convention-driven application kernel, async SQLAlchemy ORM,
enterprise infrastructure, authentication/authorization, and Jinja2 server-side
views.

**Current release:** `0.9.0`

## Folder map

```text
docs/
├── index.md                 This documentation map
├── framework/               Kernel, architecture, controllers, config, CLI
├── database/                Connections, models, queries, migrations, seeders
├── infrastructure/          Cache, queues, events, storage, scheduler
├── security/                Authentication, authorization, web security, checklist
├── frontend/                Views, assets, Vite, HTMX/Alpine, forms, SPA
├── api/                     Resources, pagination, OpenAPI
├── testing/                 Test client, debugging, profiling, CI quality
├── performance/             Benchmarks, baselines, regression comparison
├── scalability/             Stateless scaling, backpressure, topology
├── production/              Hardening, failure behavior, shutdown
├── observability/           Logging, metrics, tracing, health
├── deployment/              VM/bare-metal topology, systemd, Nginx, workers
├── compatibility/           Evidence-based runtime and service matrix
├── release/                 Publishing, upgrade guide, v1.0 readiness
└── releases/                Historical milestone plans
```

## Start here

| Guide | Use it for |
| --- | --- |
| [Project README](../README.md) | Installation, quick starts, repository layout |
| [Architecture](framework/architecture.md) | Package boundaries, contracts, lifecycle, acceptance criteria |
| [Configuration](framework/configuration.md) | Namespaced config, typed access, secrets, profiles |
| [Environment](framework/environment.md) | `.env` precedence, profiles, production safety |
| [Service providers](framework/providers.md) | Registration, boot order, discovery, shutdown |
| [Controllers](framework/controllers.md) | Controller conventions, request injection, response helpers |
| [CLI reference](framework/cli.md) | All commands, generators, runtime commands |

## Database

| Guide | Use it for |
| --- | --- |
| [Database](database/index.md) | Connections, pooling, health checks, lifecycle |
| [Models](database/models.md) | SQLAlchemy declarative models |
| [Queries](database/queries.md) | Filters, ordering, pagination, CRUD, aggregates |
| [Relationships](database/relationships.md) | Relationship helpers and eager loading |
| [Transactions](database/transactions.md) | Sessions, transactions, savepoints |
| [Schema builder](database/schema.md) | Tables, columns, indexes, constraints |
| [Migrations](database/migrations.md) | Alembic workflows and safety |
| [Seeders](database/seeders.md) | Seeders and deterministic factories |
| [Compatibility](database/compatibility.md) | Driver matrix and limitations |

## Infrastructure

| Guide | Use it for |
| --- | --- |
| [Infrastructure](infrastructure/index.md) | Cache, queues, events, storage, scheduler, observability |
| [v0.5 infrastructure plan](releases/v0.5.0.md) | Historical implementation scope and capability matrix |

## Security

| Guide | Use it for |
| --- | --- |
| [Authentication](security/authentication.md) | Argon2id, login/logout, sessions, API tokens, password reset |
| [Authorization](security/authorization.md) | RBAC, gates, policies, authorization middleware |
| [Web security](security/web-security.md) | CSRF, CORS, rate limits, headers, proxies, redirects |
| [Security checklist](security/checklist.md) | Production security review and release gate |
| [v0.4 security scope](releases/v0.4.0.md) | Historical security milestone |

## Views and frontend

| Guide | Use it for |
| --- | --- |
| [Views](frontend/views.md) | Jinja2 engine, layouts, components, URL helpers, error pages |
| [Static assets](frontend/assets.md) | Static serving, fingerprinting, manifests |
| [Vite](frontend/vite.md) | Dev server, HMR, manifests, production entries, React refresh |
| [HTMX and Alpine](frontend/htmx-alpine.md) | Partial rendering, response headers, Alpine helpers |
| [Forms](frontend/forms.md) | Pydantic forms, validation, old input, flash, CSRF |
| [v0.6 view plan](releases/v0.6.0.md) | Historical view milestone and capability matrix |

## API

| Guide | Use it for |
| --- | --- |
| [API resources, pagination, OpenAPI](api/index.md) | Safe serialization, offset/cursor pagination, OpenAPI 3.1 |
| [React and Vue integration](frontend/spa.md) | Decoupled SPA deployment, auth, CORS, API consumption |
| [v0.7 API/frontend plan](releases/v0.7.0.md) | Historical API and frontend milestone |

## Testing and developer tooling

| Guide | Use it for |
| --- | --- |
| [Testing](testing/index.md) | ASGI test client, fixtures, overrides, database isolation, factories |
| [Debugging](testing/debugging.md) | Redaction, request/route/DI inspection, CLI diagnostics |
| [Profiling](testing/profiling.md) | Request/SQL/N+1/memory profiling, job timing |
| [Quality and CI](testing/quality.md) | Ruff, mypy, coverage, Bandit, pip-audit, GitHub Actions |
| [v0.8 testing/tooling plan](releases/v0.8.0.md) | Historical testing and tooling milestone |

## Performance and operations

| Guide | Use it for |
| --- | --- |
| [Performance](performance/index.md) | Benchmark suite, current baseline, optimization evidence |
| [Scalability](scalability/index.md) | Stateless scaling, topology, backpressure, shared state |
| [Production configuration](production/index.md) | Hardening, failure behavior, secrets, shutdown |
| [Observability](observability/index.md) | Logging, metrics, tracing, health/readiness/liveness |
| [Deployment](deployment/index.md) | VM/bare-metal topology, systemd, Nginx, workers, scheduler |
| [Compatibility](compatibility/index.md) | Evidence-based runtime, database, Redis, storage matrix |

## Release

| Guide | Use it for |
| --- | --- |
| [Publishing to PyPI](release/publishing.md) | Build, token setup, TestPyPI, PyPI, 429 recovery, verification |
| [Upgrade guide](release/upgrade.md) | v0.8.0 → v0.9.0 changes and behavior review |
| [v1.0.0 readiness](release/readiness.md) | Remaining certification, quality, and operations gaps |
| [v0.9.0 plan](releases/v0.9.0.md) | Performance, scalability, and production hardening scope |

## Package map

| Distribution | Import | Responsibility |
| --- | --- | --- |
| `klyro-core` | `klyro` | Kernel, HTTP, routing, middleware, providers, DI, config |
| `klyro-cli` | `klyro_cli` | CLI, generators, project template |
| `klyro-database` | `klyro_database` | Async SQLAlchemy ORM, queries, migrations, seeders |
| `klyro-infrastructure` | `klyro_infrastructure` | Cache, queues, events, storage, scheduler, observability |
| `klyro-security` | `klyro_security` | Authentication, sessions, tokens, RBAC, web security |
| `klyro-view` | `klyro_view` | Jinja2 views, assets, forms, HTML/streaming responses |
| `klyro-api` | `klyro_api` | Resources, pagination, OpenAPI 3.1 |
| `klyro-vite` | `klyro_vite` | Vite manifest/dev-server/HMR helpers |
| `klyro-testing` | `klyro_testing` | Test client, database harness, factories, diagnostics, profiling |

## Documentation conventions

- Public APIs use the package import names above.
- Examples assume an `Application` instance named `app` unless stated otherwise.
- Optional services such as Redis, S3, PostgreSQL, and MySQL are implemented but
  are not claimed as live-certified by the default test suite.
- Versioned implementation plans are historical records. Current behavior is
  defined by the architecture and user guides.
- Commands are shown for a POSIX shell unless a Windows variant is required.

## Historical plans

- [v0.2.0 plan](releases/v0.2.0.md)
- [v0.3.0 plan](releases/v0.3.0.md)
- [v0.4.0 security scope](releases/v0.4.0.md)
- [v0.5.0 infrastructure plan](releases/v0.5.0.md)
- [v0.6.0 view plan](releases/v0.6.0.md)
- [v0.7.0 API/frontend plan](releases/v0.7.0.md)
- [v0.8.0 testing/tooling plan](releases/v0.8.0.md)
- [v0.9.0 performance/production plan](releases/v0.9.0.md)

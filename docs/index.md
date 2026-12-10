# Klyro Documentation

Klyro is an independent, modular, async-native Python web framework built on
ASGI. It provides a convention-driven application kernel, async SQLAlchemy ORM,
enterprise infrastructure, authentication/authorization, and Jinja2 server-side
views.

**Current release:** `1.1.0` — Build Beyond Boundaries.

## Start here

| Guide | Use it for |
| --- | --- |
| [Getting started](getting-started/index.md) | Create and run your first application |
| [Installation](getting-started/installation.md) | Packages, extras, Python requirements |
| [First application tutorial](getting-started/tutorial.md) | Model, migration, controller, tests |
| [Fundamentals](fundamentals/index.md) | Request lifecycle and core concepts |
| [Architecture](architecture/index.md) | Package boundaries and contracts |
| [Architecture handbook (Word)](Klyro_Technical_Architecture_and_Forward_Roadmap_v1.0.docx) | 117-page technical, product, security, operations, and roadmap handbook |
| [Troubleshooting](troubleshooting/index.md) | Common failures and diagnostics |

## Framework guides

| Guide | Use it for |
| --- | --- |
| [Routing](routing/index.md) | Decorators, path parameters, names, errors |
| [Controllers](controllers/index.md) | Actions, injection, response helpers |
| [Middleware](middleware/index.md) | Request wrapping, ordering, built-ins |
| [Dependency injection](dependency-injection/index.md) | Container, lifetimes, overrides |
| [Configuration](configuration/index.md) | Namespaces, environment, secrets, validation |
| [Service providers](framework/providers.md) | Registration, boot order, shutdown |
| [CLI reference](framework/cli.md) | All commands and generators |
| [Plugins and extension points](plugins/index.md) | Providers, adapters, CLI extensions |
| [API reference](api-reference/index.md) | Public exports by package |

## Database

| Guide | Use it for |
| --- | --- |
| [Database](database/index.md) | Connections, pooling, health, lifecycle |
| [Models](database/models.md) | SQLAlchemy declarative models |
| [Queries](database/queries.md) | Filters, ordering, pagination, CRUD |
| [Relationships](database/relationships.md) | Relationship helpers and eager loading |
| [Transactions](database/transactions.md) | Sessions, transactions, savepoints |
| [Schema builder](database/schema.md) | Tables, columns, indexes, constraints |
| [Migrations](migrations/index.md) | Alembic workflow, status, rollback, safety |
| [Seeders](database/seeders.md) | Seeders and deterministic factories |
| [Database compatibility](database/compatibility.md) | Driver matrix and limits |

## Authentication and authorization

| Guide | Use it for |
| --- | --- |
| [Authentication](authentication/index.md) | Passwords, sessions, tokens, reset |
| [Authorization](authorization/index.md) | RBAC, gates, policies, middleware |
| [Security model](security/security-model.md) | Assets, trust boundaries, controls |
| [Production checklist](security/production-checklist.md) | Deployment security gate |
| [Security checklist](security/checklist.md) | Full application review |
| [Web security](security/web-security.md) | CSRF, CORS, headers, proxies, redirects |

## Infrastructure

| Guide | Use it for |
| --- | --- |
| [Infrastructure overview](infrastructure/index.md) | Services, configuration, lifecycle |
| [Cache](cache/index.md) | Memory/Redis stores, namespaces, failover |
| [Queues](queues/index.md) | Jobs, workers, retries, backpressure |
| [Events](events/index.md) | Listeners, subscribers, queued events |
| [Storage](storage/index.md) | Local/S3 disks, uploads, path safety |
| [Scheduling](scheduling/index.md) | Recurring tasks and locks |
| [Observability](observability/index.md) | Logging, metrics, tracing, health |

## Views, frontend, and API

| Guide | Use it for |
| --- | --- |
| [Views](views/index.md) | Jinja2 rendering, errors, forms |
| [Frontend](frontend/index.md) | Assets, Vite, HTMX/Alpine, SPA |
| [API resources, pagination, OpenAPI](api/index.md) | Safe serialization and documentation |
| [React and Vue integration](frontend/spa.md) | Decoupled SPA deployment |

## Testing and quality

| Guide | Use it for |
| --- | --- |
| [Testing](testing/index.md) | Test client, fixtures, database isolation |
| [Debugging](testing/debugging.md) | Redaction and inspection |
| [Profiling](testing/profiling.md) | Request/SQL/N+1/memory profiling |
| [Quality and CI](testing/quality.md) | Ruff, mypy, coverage, Bandit, pip-audit |

## Performance and operations

| Guide | Use it for |
| --- | --- |
| [Performance](performance/index.md) | Benchmarks, baselines, regression comparison |
| [Scalability](scalability/index.md) | Stateless scaling, backpressure, topology |
| [Production configuration](production/index.md) | Hardening, failure behavior, shutdown |
| [Deployment](deployment/index.md) | VM/bare-metal topology, systemd, Nginx |
| [Compatibility](compatibility/index.md) | Runtime and service certification |

## Release and policy

| Guide | Use it for |
| --- | --- |
| [Upgrade from v0.9](upgrade/index.md) | 1.0.0 upgrade steps and behavior review |
| [Backward compatibility](compatibility/backward-compatibility.md) | 1.x guarantees and exceptions |
| [Deprecation policy](compatibility/deprecation-policy.md) | Warning and removal process |
| [Publishing to PyPI](release/publishing.md) | Build, tokens, trusted publishing |
| [v1.0.0 readiness](release/readiness.md) | Verification evidence and remaining limits |
| [v1.0.0 assessment](release/v1.0.0-assessment.md) | Subsystem classification and release decision |
| [v1.2.0 development plan](releases/v1.2.0.md) | In-progress scope, workstreams, and release checklist |
| [CHANGELOG](../CHANGELOG.md) | Historical changes |
| [Release notes](../RELEASE_NOTES.md) | 1.0.0 release summary |
| [Security policy](../SECURITY.md) | Vulnerability reporting |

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
| `klyro-testing` | `klyro_testing` | Test client, database harness, factories, diagnostics |

## Documentation conventions

- Public APIs use the package import names above; `__all__` is authoritative.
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

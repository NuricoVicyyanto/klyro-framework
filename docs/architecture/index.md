# Architecture

Klyro separates the kernel from optional capabilities so applications install only
what they use.

```text
klyro-core
├── ASGI types
├── Request/Response
├── Router
├── Middleware protocol
├── Application lifecycle
├── Config/environment
├── Container
├── Controllers and providers
└── Exceptions

klyro-database       SQLAlchemy ORM, queries, migrations, seeders
klyro-infrastructure cache, queues, events, storage, scheduler, observability
klyro-security       authentication, sessions, tokens, RBAC, web security
klyro-view           Jinja2 views, assets, forms, error pages
klyro-api            resources, pagination, OpenAPI
klyro-vite           optional Vite integration
klyro-testing        test client, database harness, factories, diagnostics
```

`klyro-core` does not import SQLAlchemy, Alembic, Redis, APScheduler, aioboto3, or
a database driver. Optional packages depend on core, not the reverse.

## Boundaries

- `klyro-cli` depends on the framework packages used by the generated skeleton.
- `klyro-security` and `klyro-view` may depend on database/infrastructure where
  documented; the reverse dependency does not exist.
- HTTP abstractions never import a server implementation.
- `Application` remains a plain ASGI callable.

## Lifecycle

- Providers register synchronously and boot once.
- Provider dependencies are topological.
- Infrastructure managers are instance-local and close on shutdown.
- Database sessions are per operation/request, never container singletons.
- In-memory state is process-local.

## Full architecture

See [Architecture — v1.0.0](../framework/architecture.md) for package tables,
contracts, security boundaries, compatibility rules, and acceptance verification.

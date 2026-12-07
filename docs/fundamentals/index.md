# Fundamentals

Klyro is a modular ASGI framework. Understanding the request lifecycle and the
package boundaries is enough to read the rest of the documentation.

## Request lifecycle

1. The ASGI server receives an HTTP request.
2. `Application` builds a `Request` with headers, query parameters, cookies, and
   body (subject to limits).
3. Middleware runs outermost-to-innermost.
4. The router selects a route or raises `NotFoundError`/`MethodNotAllowedError`.
5. The handler is invoked with request/path/service injection.
6. The return value is converted to a `Response`.
7. Exceptions become handlers or consistent JSON error responses.
8. Middleware may add headers, commit sessions, or record metrics.
9. The response is sent and resources are released.

## Application lifecycle

- `Application.start()` runs startup hooks and boots providers in dependency
  order.
- `Application.shutdown()` runs shutdown hooks in reverse order and closes the
  container.
- ASGI lifespan maps to the same lifecycle.
- Startup failure cleans up and leaves the application stopped.

## Packages

| Package | Responsibility |
| --- | --- |
| `klyro` | Kernel, HTTP, routing, middleware, DI, providers, config |
| `klyro_cli` | CLI, generators, project skeleton |
| `klyro_database` | Async SQLAlchemy ORM, queries, migrations, seeders |
| `klyro_infrastructure` | Cache, queues, events, storage, scheduler, observability |
| `klyro_security` | Authentication, sessions, tokens, RBAC, web security |
| `klyro_view` | Jinja2 views, assets, forms, HTML responses |
| `klyro_api` | Resources, pagination, OpenAPI |
| `klyro_vite` | Optional Vite manifest/dev-server helpers |
| `klyro_testing` | Test client, database harness, factories, diagnostics |

## Core concepts

- [Architecture](../architecture/index.md)
- [Routing](../routing/index.md)
- [Controllers](../controllers/index.md)
- [Middleware](../middleware/index.md)
- [Dependency injection](../dependency-injection/index.md)
- [Configuration](../configuration/index.md)
- [Service providers](../framework/providers.md)

## Public API strategy

A package's `__all__` is the authoritative public export list. Names beginning
with `_` and private modules are not public. See the
[API reference](../api-reference/index.md) and the
[backward compatibility policy](../compatibility/backward-compatibility.md).

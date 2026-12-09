# CLI Reference

## Commands

```bash
klyro --version
klyro about
klyro new NAME [--path PATH]
klyro install [--no-dev] [--frozen] [--dry-run]
klyro serve [--host HOST] [--port PORT] [--reload] [--app MODULE:ATTR]
klyro route:list [--app MODULE:ATTR] [--json]
klyro make:controller NAME
klyro make:service NAME
klyro make:middleware NAME
klyro make:provider NAME
klyro make:exception NAME
klyro make:model NAME
klyro make:policy NAME
klyro make:resource NAME
klyro make:api-controller NAME
klyro make:auth
klyro make:view NAME
klyro view:clear
klyro assets:build [--vite]
klyro assets:dev
klyro assets:manifest
klyro api:docs [--title TITLE] [--version VERSION] [--output PATH]
klyro test [--coverage] [--cov-fail-under N] [-- PYTEST_ARGS...]
klyro doctor [--production] [--json]
klyro config:check [--strict]
klyro benchmark [--iterations N] [--output PATH] [--json] [--compare PATH]
klyro db:check
klyro debug:routes
klyro debug:config
klyro make:migration NAME [--connection NAME] [--no-autogenerate]
klyro migrate [--connection NAME] [--revision REVISION]
klyro migrate:status [--connection NAME]
klyro migrate:rollback [--steps N] [--force]
klyro migrate:reset [--force]
klyro migrate:fresh [--force]
klyro db:seed [--connection NAME] [--seeder CLASS]
klyro cache:clear [--store NAME] [--namespace NAME]
klyro queue:work [--once]
klyro queue:failed [--json]
klyro queue:retry [JOB_ID] [--all]
klyro queue:flush [--force]
klyro schedule:run
klyro schedule:list
```

All commands use Click exit codes. User-facing failures produce a non-zero exit
code and a clear error line.

## `klyro install`

Installs the current project's dependencies from the nearest generated project
root. It prefers `uv sync` and falls back to installing the dependency list from
`pyproject.toml` with `python -m pip` when `uv` is unavailable. The fallback does
not try to build the application as a package.

- `--no-dev` excludes the development dependency group (uv).
- `--frozen` requires the existing lockfile (uv).
- `--dry-run` prints the command without executing it.

## `klyro serve`

- Loads `.env` and the selected profile before importing the application.
- Reads `server.host` and `server.port` from application configuration when
  flags are omitted.
- Delegates to Uvicorn with the application import string.
- Supports `--reload`.

Environment selection can be controlled with `KLYRO_ENV=production klyro serve`
or `APP_ENV` in `.env`.

## `klyro route:list`

Loads the application and prints method, path, and handler in registration
order. Controller routes appear with their bound action names. Provider
registration runs during application import, so provider routes are included.

Use `--json` for CI, dashboards, or custom tooling:

```bash
klyro route:list --json
```

The JSON payload contains `app`, `count`, and a `routes` array with `method`,
`path`, `name`, and `handler`.

## Generators

| Command | Path | Class |
| --- | --- | --- |
| `make:controller Billing` | `app/controllers/billing_controller.py` | `BillingController` |
| `make:service Billing` | `app/services/billing_service.py` | `BillingService` |
| `make:middleware Audit` | `app/middleware/audit_middleware.py` | `AuditMiddleware` |
| `make:provider Billing` | `app/providers/billing_service_provider.py` | `BillingServiceProvider` |
| `make:exception Payment` | `app/exceptions/payment_exception.py` | `PaymentException` |
| `make:model Note` | `app/models/note.py` | `Note` |
| `make:policy UserPolicy` | `app/policies/user_policy.py` | `UserPolicy` |
| `make:view users/index` | `resources/views/pages/users/index.html` | `Users Index` |
| `make:resource UserResource` | `app/resources/user_resource.py` | `UserResource` |
| `make:api-controller UserController` | `app/controllers/api/user_controller.py` | `UserController` |

- Names accept snake_case, kebab-case, or PascalCase.
- Existing suffixes are not duplicated.
- Commands search parent directories for `pyproject.toml`, `bootstrap/app.py`,
  and `app/`, so they work from subdirectories.
- Missing names prompt interactively.
- `--no-interaction` fails with a clear error instead of prompting.
- `--force` overwrites an existing file; without it, existing files are
  protected.
- Generated source is compiled before writing.
- Output includes the relative path, class name, and a registration hint.

## Database and migrations

- `make:migration` initializes `database/migrations` on demand and autogenerates
  from modules under `app.models`.
- `migrate` applies revisions; `migrate:status` reports current/head state.
- `migrate:rollback`, `migrate:reset`, and `migrate:fresh` are destructive.
  They prompt unless `--force` is supplied. Production migrations require
  `--force`.
- `db:seed` discovers seeders from `database/seeders`; `--seeder` filters by
  class or qualified name.
- Database commands load the application to resolve configuration and the
  selected environment profile.

See [migrations.md](../database/migrations.md), [seeders.md](../database/seeders.md), and
[database-compatibility.md](../database/compatibility.md).

## Authentication scaffold

`klyro make:auth` creates:

- `config/security.py`
- `app/models/user.py`
- `app/models/security.py` (registers API-token and RBAC models for migrations)
- `app/providers/auth_service_provider.py`
- `app/policies/user_policy.py`

It never overwrites existing files unless `--force` is supplied. After generation,
create a migration for the User and security tables, then let provider discovery
register `AuthServiceProvider`. See [authentication.md](../security/authentication.md).

`klyro make:policy UserPolicy` creates a deny-by-default policy under
`app/policies`. `klyro make:middleware AuthMiddleware` uses the existing
middleware generator.

## Views and assets

- `make:view home` and `make:view users/index` create templates under
  `resources/views/pages`. Existing files are protected unless `--force` is used.
- `view:clear` removes compiled view cache directories.
- `assets:build` fingerprints `resources/assets` into `public/static` and writes
  the manifest. With `--vite`, it runs the project's `npm run build` instead.
- `assets:dev` runs `npm run dev` for the optional Vite dev server. It requires
  `package.json` and `npm` on `PATH`.
- `assets:manifest` writes the manifest when missing and prints it.
- Klyro does not implement a JavaScript bundler.

See [views.md](../frontend/views.md), [assets.md](../frontend/assets.md), and [forms.md](../frontend/forms.md).

## API documentation

- `api:docs` loads `bootstrap.app:app`, generates an OpenAPI 3.1 document from
  `/api` routes (configurable with `--prefix`), and prints it or writes it with
  `--output`.
- Route metadata supplies summaries, tags, request/response Pydantic models,
  status codes, and security schemes.
- Swagger UI and ReDoc can be mounted with `ApiDocs`; the generated application
  does not mount them by default.

See [api.md](../api/index.md).

## Testing and diagnostics

- `test` runs the project's pytest suite from the project root. `--coverage`
  enables application coverage; `--cov-fail-under` sets a threshold.
- `doctor` checks Python, Klyro/dependencies, environment, configuration, database,
  cache, queue, storage health/permissions, and common production warnings.
  `--production` adds strict production checks and exits non-zero on critical
  errors. `--json` emits a stable machine-readable report with `exit_code` and a
  `checks` array.
- `config:check` validates required configuration keys without printing values.
  `--strict` applies production hardening rules and exits non-zero on critical
  errors.
- `benchmark` runs local component benchmarks. `--json` emits the full report;
  `--output` writes it; `--compare` checks against a stored baseline and exits
  non-zero on regressions beyond the threshold.
- `db:check` checks every configured database connection and exits non-zero on
  failure.
- `debug:routes` prints method, path, name, and handler module.
- `debug:config` prints redacted configuration; secrets and URL passwords are
  masked.

See [testing.md](../testing/index.md), [debugging.md](../testing/debugging.md),
[quality.md](../testing/quality.md), and [performance](../performance/index.md).

## Infrastructure

- `cache:clear` starts the application, clears one store or namespace, and shuts
  down. Use `--namespace` to leave other namespaces intact.
- `queue:work` starts the worker in the foreground and stops on SIGINT/SIGTERM.
  `--once` processes at most one currently available job.
- `queue:failed` lists failed jobs; `--json` emits machine-readable records.
- `queue:retry` retries one job ID, or every failed job with `--all`.
- `queue:flush` removes failed jobs and prompts unless `--force` is supplied.
- `schedule:run` runs the scheduler without an HTTP server; `schedule:list`
  prints registered tasks and next run times.
- Infrastructure commands require `InfrastructureServiceProvider` in the loaded
  application. The generated bootstrap registers it by default.

See [infrastructure.md](../infrastructure/index.md).

## Extending the CLI

```python
import click
from klyro_cli.main import build_cli
from klyro_cli.registry import CommandRegistry


@click.command("health")
def health_command() -> None:
    click.echo("ok")


cli = build_cli(CommandRegistry([health_command]))
```

`CommandRegistry` rejects duplicate and unnamed commands, exposes deterministic
command names/order, and installs into a Click group. `build_cli()` creates a
fresh group, so tests and embedders do not mutate the default CLI.

## Test utilities

```python
from klyro_cli.testing import invoke_cli

result = invoke_cli(["route:list"], cwd=project_root)
assert result.exit_code == 0
```

`invoke_cli` restores the original working directory after invocation.

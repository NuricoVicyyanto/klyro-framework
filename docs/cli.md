# CLI Reference

## Commands

```bash
klyro --version
klyro about
klyro new NAME [--path PATH]
klyro serve [--host HOST] [--port PORT] [--reload] [--app MODULE:ATTR]
klyro route:list [--app MODULE:ATTR]
klyro make:controller NAME
klyro make:service NAME
klyro make:middleware NAME
klyro make:provider NAME
klyro make:exception NAME
klyro make:model NAME
klyro make:migration NAME [--connection NAME] [--no-autogenerate]
klyro migrate [--connection NAME] [--revision REVISION]
klyro migrate:status [--connection NAME]
klyro migrate:rollback [--steps N] [--force]
klyro migrate:reset [--force]
klyro migrate:fresh [--force]
klyro db:seed [--connection NAME] [--seeder CLASS]
```

All commands use Click exit codes. User-facing failures produce a non-zero exit
code and a clear error line.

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

## Generators

| Command | Path | Class |
| --- | --- | --- |
| `make:controller Billing` | `app/controllers/billing_controller.py` | `BillingController` |
| `make:service Billing` | `app/services/billing_service.py` | `BillingService` |
| `make:middleware Audit` | `app/middleware/audit_middleware.py` | `AuditMiddleware` |
| `make:provider Billing` | `app/providers/billing_service_provider.py` | `BillingServiceProvider` |
| `make:exception Payment` | `app/exceptions/payment_exception.py` | `PaymentException` |
| `make:model Note` | `app/models/note.py` | `Note` |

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

See [migrations.md](migrations.md), [seeders.md](seeders.md), and
[database-compatibility.md](database-compatibility.md).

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

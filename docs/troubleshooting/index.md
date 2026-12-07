# Troubleshooting

## `klyro` is not found

Install the CLI in the active environment:

```bash
pip install "klyro-cli==1.0.0"
```

In a source checkout, use `uv run klyro ...`.

## `klyro install` fails

- Confirm you are inside a generated project (contains `pyproject.toml`,
  `bootstrap/app.py`, and `app/`).
- Install [uv](https://docs.astral.sh/uv/) or let the command fall back to
  `python -m pip install -e .`.
- If the project was generated from a source checkout, `[tool.uv.sources]` points
  at local paths. Those paths must still exist.

## The application cannot be imported

- Run from the project root.
- Check that `bootstrap/app.py` defines `app`.
- Run `klyro doctor` for dependency and configuration details.
- Avoid mixing Klyro package versions.

## Port already in use

```bash
klyro serve --port 8001
```

Set `APP_PORT` or `server.port` for a persistent default.

## Database errors

- Confirm `DATABASE_URL` points at the intended database.
- Run `klyro migrate` and `klyro migrate:status`.
- Run `klyro db:check`.
- SQLite cannot be shared across multiple hosts; use PostgreSQL/MySQL for
  multi-process production deployments.
- PostgreSQL/MySQL require the matching optional driver and a live service.

## Migrations fail

- Review the generated revision.
- SQLite has limited `ALTER TABLE`; use Alembic batch mode as generated.
- Destructive commands require `--force`; production destructive commands always
  do.
- Restore from a tested backup if a migration cannot be rolled back safely.

## Static files or views are missing

- Confirm `resources/views` and `resources/assets` exist.
- Run `klyro view:clear` after template changes if caching is enabled.
- Run `klyro assets:build` or configure Vite.
- Check that `public/static` is served by Klyro or the reverse proxy.

## Authentication returns 401/403

- 401 means no authenticated principal; check the session cookie or bearer token.
- 403 means the principal is authenticated but denied; check roles, permissions,
  and policies.
- CSRF failures return 403 for unsafe methods; send the CSRF header or disable it
  only for endpoints with independent authentication.

## Optional services are skipped

PostgreSQL, MySQL, Redis, and S3 tests skip without their environment variables.
They are not reported as certified. See the
[compatibility matrix](../compatibility/index.md).

## Diagnostics

```bash
klyro doctor
klyro doctor --production
klyro config:check --strict
klyro debug:routes
klyro debug:config
klyro benchmark --iterations 1000
```

# Contributing to Klyro

Thanks for helping improve Klyro.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Development setup

```bash
git clone https://github.com/NuricoVicyyanto/klyro-framework.git
cd klyro-framework
uv sync
```

## Quality gates

Run all of these before opening a pull request:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
```

Generated-project checks are included in the integration suite. For database
changes, the default SQLite suite must pass. PostgreSQL/MySQL tests are optional
and require explicit service URLs; do not claim a driver is certified without
running those tests.

## Design rules

- Keep `klyro-core` independent of SQLAlchemy, Alembic, and database drivers.
- Preserve public v0.1.0, v0.2.0, and v0.3.0 contracts unless a breaking change is
  explicitly documented and approved.
- Use SQLAlchemy and Alembic rather than recreating database internals.
- Use parameterized queries and validated identifiers. Never build unsafe SQL
  from user input.
- Do not introduce global mutable sessions or shared request state.
- Keep writes inside explicit transaction boundaries.
- Add unit tests for every public API and integration tests for behavior.
- Keep type annotations complete; strict mypy must pass.
- Do not commit credentials, `.env` files, database files, or secrets.
- Keep generated-project templates runnable and lint/type clean.

## Pull requests

Include:

1. The problem and intended behavior.
2. A concise implementation summary.
3. Test and verification commands.
4. Any compatibility or migration notes.
5. Documentation updates for public behavior.

## License

By contributing, you agree that your contributions are licensed under the
repository's MIT License.

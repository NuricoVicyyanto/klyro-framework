# Quality and CI

Klyro standardizes local and CI checks on:

- Ruff
- Ruff format
- strict mypy
- pytest
- pytest-cov
- Bandit
- pip-audit
- Hypothesis for property-style tests where useful

## Local quality commands

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov=packages --cov-report=term-missing --cov-report=xml
uv run bandit -r packages -x "*/templates/*,*/tests/*"
uv run pip-audit
```

`klyro test --coverage` runs pytest with application coverage from a generated
project:

```bash
klyro test --coverage --cov-fail-under 80
```

Coverage percentages must come from an actual report. The v1.0.0 source-only
measurement is **84.4%** (test files excluded). CI enforces an aggregate floor of
**80%**; critical paths such as authentication, authorization, routing, sessions,
and migrations are reviewed individually rather than relying on one aggregate
number.

## GitHub Actions

`.github/workflows/ci.yml` runs:

- **quality**: Ruff, format, mypy, Bandit, pip-audit on Python 3.12
- **tests**: pytest with source coverage and an 80% floor on Python 3.11 and 3.12
- **package**: builds all workspace distributions and runs `twine check`

The workflow installs `uv`, syncs the workspace, and does not require Docker or
production services. Optional PostgreSQL/MySQL/Redis/S3 tests skip when their
service URLs are absent.

## Generated projects

Generated projects include pytest, pytest-asyncio, pytest-cov, Hypothesis, and
klyro-testing in their development dependency group. Their tests run with:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

## Security scans

Bandit and pip-audit are part of CI. Intentional patterns may use scoped
`# nosec` annotations with a written rationale. Local workspace packages are not
on PyPI; pip-audit reports them as unauditable, while third-party dependencies
are audited normally.

## Contribution expectations

- Add tests for behavior changes and bug fixes.
- Run the full quality command set before opening a pull request.
- Never include secrets or production data in tests, fixtures, snapshots, or CI
  logs.
- Do not add a custom test runner, debugger, or JavaScript bundler.
- Keep optional services optional; default tests must use memory/SQLite.
- Update docs and changelog for public API changes.

# Contributing to Klyro

Thank you for contributing to Klyro. This guide explains how to prepare changes,
run the quality gates, and submit work that maintainers can review efficiently.

Klyro is a stable 1.x project. Contributions are expected to preserve documented
public APIs, follow the compatibility policy, and include evidence for behavior
changes.

## Code of Conduct

All participants must follow the [Code of Conduct](CODE_OF_CONDUCT.md). Technical
disagreement is welcome. Harassment, personal attacks, and disclosure of private
information are not.

Security vulnerabilities must be reported privately according to
[SECURITY.md](SECURITY.md). Do not open a public issue for a vulnerability.

## Ways to contribute

Contributions are welcome in these areas:

- bug reports with reproduction steps;
- fixes for confirmed defects;
- tests for untested behavior;
- documentation corrections and examples;
- performance measurements with reproducible methodology;
- security hardening with tests;
- compatibility reports for supported Python and database versions;
- review of pull requests and proposals.

Large features, new public APIs, new dependencies, and compatibility exceptions
should be discussed in an issue before implementation. This avoids work that
cannot be accepted under the release policy.

## Before you start

1. Search existing issues and pull requests for related work.
2. Open an issue for large changes, new public APIs, or dependency changes.
3. Confirm that the change fits the project scope.
4. Read the [architecture](docs/framework/architecture.md),
   [compatibility policy](docs/compatibility/backward-compatibility.md), and
   [deprecation policy](docs/compatibility/deprecation-policy.md).
5. Keep changes focused. Separate unrelated refactoring from behavior changes.

## Development setup

Requirements:

- Python 3.11 or newer;
- [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/NuricoVicyyanto/klyro-framework.git
cd klyro-framework
uv sync
uv run klyro --version
```

The workspace contains nine packages under `packages/`, integration tests under
`tests/integration/`, reference applications under `examples/`, and benchmarks
under `benchmarks/`.

## Repository layout

```text
packages/klyro-core/              Kernel, HTTP, routing, DI, providers, configuration
packages/klyro-cli/               CLI, generators, project skeleton
packages/klyro-database/          ORM, queries, migrations, seeders
packages/klyro-infrastructure/    Cache, queues, events, storage, scheduler, observability
packages/klyro-security/          Authentication, authorization, sessions, tokens
packages/klyro-view/              Jinja2 views, assets, forms, HTML responses
packages/klyro-api/               Resources, pagination, OpenAPI
packages/klyro-vite/              Optional Vite helpers
packages/klyro-testing/           Test client, database harness, factories, diagnostics
tests/integration/                Cross-package and release acceptance tests
examples/                         Reference applications
docs/                             User, operations, security, and release documentation
```

## Coding standards

- Keep `klyro-core` independent of SQLAlchemy, Alembic, Redis, APScheduler,
  aioboto3, and database drivers.
- Do not introduce a second dependency container, router, test runner, debugger,
  or middleware protocol.
- Use SQLAlchemy and Alembic rather than recreating database internals.
- Use parameterized queries and controlled identifier helpers. Never construct
  unsafe SQL from user input.
- Keep database sessions scoped to a request or an explicit context. Do not share
  sessions across concurrent tasks.
- Keep writes inside explicit transaction boundaries.
- Close resources during application shutdown.
- Keep optional integrations optional. Import optional dependencies lazily.
- Keep type annotations complete. Strict mypy must pass.
- Do not commit credentials, `.env` files, database files, tokens, or secrets.
- Do not add generated caches or build artifacts to the repository.

## Public API rules

- A package's `__all__` is its authoritative public surface.
- Additive changes are preferred within the 1.x series.
- Removing or renaming a documented public API requires a deprecation period and
  a major release.
- New public APIs require documentation and tests.
- Internal modules and names beginning with `_` are not public API.
- Compatibility exceptions must be documented in `CHANGELOG.md` and
  `RELEASE_NOTES.md`.

## Testing requirements

Every behavior change should include tests. Choose the smallest test that proves
the behavior and add integration coverage when subsystems interact.

```bash
uv run pytest
uv run pytest tests/integration -q
uv run pytest --cov=packages --cov-report=term-missing
```

Guidelines:

- Add unit tests for public functions, classes, and error paths.
- Add integration tests for provider lifecycles, database behavior, CLI flows,
  generated projects, and security boundaries.
- Do not weaken or delete a failing test to obtain a passing build. Fix the cause
  or document a confirmed compatibility exception.
- Optional PostgreSQL, MySQL, Redis, and S3 tests require explicit service URLs.
  If they are not configured, they skip and must not be described as certified.
- Timing-sensitive tests should use events, deterministic synchronization, and
  generous bounds rather than fixed sleeps where possible.

## Quality gates

Run the full local gate before opening a pull request:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run bandit -r packages -x "*/templates/*,*/tests/*"
uv run pip-audit
```

The current release policy requires:

- all tests passing;
- source coverage at or above the configured 80 percent floor;
- no unresolved Bandit findings;
- no known dependency vulnerabilities in audited packages;
- generated projects passing their own tests, Ruff, and mypy checks.

## Documentation

Documentation is part of the product. Update it when behavior, commands, public
APIs, configuration keys, or security guidance change.

- Use ASCII punctuation in documentation. Avoid em dashes and decorative
  typography.
- Use tested commands and APIs. Do not document hypothetical behavior.
- Add links to related guides rather than duplicating long explanations.
- Keep security claims evidence-based. Do not claim certification or zero
  vulnerabilities without evidence.
- Run the documentation link test as part of the suite.

Documentation starts at [docs/index.md](docs/index.md).

## Commit guidelines

A good commit is focused and explainable:

- use the imperative mood in the subject line;
- keep the subject concise;
- describe why the change is needed in the body when the reason is not obvious;
- include compatibility or migration notes when relevant;
- avoid mixing unrelated formatting changes with behavior changes.

Examples:

```text
fix: reject unsafe cursor payloads
feat: add configurable queue backpressure
docs: clarify production session requirements
test: cover generated project install workflow
```

## Pull request process

A pull request should include:

1. A clear problem statement and intended behavior.
2. A concise implementation summary.
3. Tests that prove the behavior.
4. Commands used for verification and their results.
5. Compatibility, migration, or deprecation notes.
6. Documentation updates for public behavior.
7. Security impact, if any.

Review expectations:

- Maintainers review for correctness, scope, compatibility, security, tests, and
  documentation.
- Review comments are about the work, not the person.
- Address review comments with code, tests, or a clear technical explanation.
- A maintainer may request a narrower change if a pull request mixes unrelated
  concerns.
- Do not resolve review threads without addressing the underlying issue.

## Release process for maintainers

Release work is coordinated across all nine distributions. Do not publish a
partial set.

1. Update all package versions and version constants.
2. Update generated-project dependency bounds.
3. Update `CHANGELOG.md`, `RELEASE_NOTES.md`, and upgrade documentation.
4. Run the full quality gate and security scans.
5. Build all wheels and source distributions.
6. Verify installation in a clean environment.
7. Verify a generated project installs, starts, and passes its tests.
8. Publish only after explicit authorization.
9. Tag the release only after publication is verified.

See [docs/release/publishing.md](docs/release/publishing.md) for the current
release status and publishing procedure.

## Licensing

By contributing, you agree that your contributions are licensed under the
repository's [MIT License](LICENSE). Do not submit work that you cannot license
under these terms.

## Recognition

Contributors are credited through repository history and release notes where
appropriate. Significant reviews, bug reports, documentation work, and
reproductions are valued contributions even when they do not change code.

## Questions

Open a GitHub issue for contribution process questions that do not involve
security or personal information. For security reports, use
[SECURITY.md](SECURITY.md). For conduct concerns, follow
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

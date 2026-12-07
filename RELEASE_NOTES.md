# Klyro 1.0.0 Release Notes

**Build Beyond Boundaries.**

Klyro 1.0.0 is the first stable release: a modular, async-native Python
full-stack framework built on ASGI, SQLAlchemy 2.x, Jinja2, Click, and established
ecosystem libraries.

## Highlights

- Stable public API across nine coordinated distributions.
- Production-hardened request lifecycle: body limits, timeouts, bounded
  concurrency, cancellation safety, and graceful shutdown.
- Queue worker concurrency, backpressure, idempotency, exponential backoff with
  jitter, and failed-job tooling.
- Cache failover, observability, health/readiness/liveness, and strict production
  diagnostics.
- Argon2id authentication, server-side sessions with fixation protection, hashed
  API tokens, single-use reset tokens, deny-by-default authorization, CSRF, CORS,
  rate limiting, trusted hosts/proxies, and safe redirects.
- Jinja2 views, forms, flash, static assets, Vite/HTMX/Alpine helpers, API
  resources, pagination, and OpenAPI 3.1.
- In-process ASGI testing, database isolation, factories, profiling, and CLI
  diagnostics.
- New `klyro install` command completes the documented workflow:
  `klyro new → klyro install → klyro serve`.

## Stabilized developer workflow

```bash
klyro new my-project
cd my-project
klyro install
klyro serve
klyro route:list
klyro make:controller UserController
klyro make:model User
klyro make:migration create_users_table
klyro migrate
klyro test
klyro doctor
```

All generated-project dependency bounds are `>=1.0.0,<2.0.0`.

## Compatibility

- v0.1–v0.9 documented public APIs remain available.
- No public API removals or renames.
- No new deprecations.
- Package metadata now declares Production/Stable.
- See [backward compatibility](docs/compatibility/backward-compatibility.md) and
  [deprecation policy](docs/compatibility/deprecation-policy.md).

## Known limitations

- PostgreSQL, MySQL, Redis, and S3-compatible adapters are implemented and
  contract-tested but not live-certified in the release environment.
- In-memory sessions, rate limits, cache, queues, and scheduler locks are
  process-local.
- OAuth2/OIDC/SAML/MFA/SSO and mail delivery are out of scope.
- No formal penetration test or zero-vulnerability claim.
- macOS, Python 3.13+, PyPy, and browser/Node.js matrices are not certified.
- PyPI publication is a separate authorized release step; building artifacts does
  not publish them.

## Verification

- Full suite: **448 passed, 9 skipped**.
- Source coverage: **84.38%** (test files excluded), CI floor **80%**.
- Ruff, strict mypy, and Bandit pass; pip-audit reports no known vulnerabilities
  for audited dependencies.
- All 18 wheel/sdist artifacts build and pass `twine check`.
- A clean virtual environment installs all wheels and reports `1.0.0`.
- A generated project installs with `klyro install` and passes its test suite.

See [CHANGELOG.md](CHANGELOG.md) and
[docs/release/readiness.md](docs/release/readiness.md) for details.

## Upgrade

See [UPGRADE.md](UPGRADE.md) and
[docs/release/upgrade.md](docs/release/upgrade.md).

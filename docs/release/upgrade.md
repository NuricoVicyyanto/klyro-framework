# Upgrade Guide

Klyro 1.0.0 preserves the documented v0.1–v0.9 public APIs. No public API is
removed or renamed, and no new deprecations are introduced.

## Upgrading to 1.0.0

### 1. Upgrade all distributions together

```bash
uv add "klyro-core==1.0.0" "klyro-cli==1.0.0"
uv add "klyro-database==1.0.0" "klyro-infrastructure==1.0.0"
uv add "klyro-security==1.0.0" "klyro-view==1.0.0"
uv add "klyro-api==1.0.0" "klyro-vite==1.0.0"
uv add --dev "klyro-testing==1.0.0"
```

Do not mix minor versions across Klyro packages.

### 2. Install and diagnose

```bash
klyro install
klyro doctor
klyro config:check
```

For a production-like environment:

```bash
klyro config:check --strict
klyro doctor --production
```

Strict checks fail closed on missing production settings and never print secrets.

### 3. Review generated-project changes

New projects use:

- `klyro install` in the documented workflow;
- dependency bounds `>=1.0.0,<2.0.0`;
- the same skeleton, providers, routes, health endpoints, and tests.

Existing projects are not rewritten automatically. Add the command/documentation
changes manually if desired.

### 4. Database and deployment

- Run migrations against a staging copy before production.
- Keep a tested backup for destructive operations.
- Run the application test suite.
- Review the [production checklist](../security/production-checklist.md).

### 5. Verify

```bash
klyro test
klyro route:list
klyro benchmark --iterations 1000 --compare benchmarks/results/v0.9.0.json
```

Run benchmark comparisons only on the same hardware, Python build, and load
conditions as the baseline.

## Behavior changes

- Package metadata now declares Production/Stable.
- The CLI adds `klyro install`; existing commands/options remain.
- No runtime behavior change is required for existing applications.

## Compatibility exceptions

A security or correctness fix may require rejecting previously accepted unsafe
input. Such a change is documented in `CHANGELOG.md` and `RELEASE_NOTES.md` as a
compatibility exception. No exception is introduced in 1.0.0.

## Historical upgrade notes

- v0.9.0 changed queue retry timing to exponential backoff with jitter. Set
  `retry_backoff=False` for fixed delays.
- v0.9.0 added request limits, queue concurrency/backpressure, cache failover,
  strict diagnostics, and health routes.

## Related

- [Backward compatibility](../compatibility/backward-compatibility.md)
- [Deprecation policy](../compatibility/deprecation-policy.md)
- [Root UPGRADE.md](../../UPGRADE.md)

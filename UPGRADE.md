# Upgrading Klyro

This file summarizes upgrades. The detailed guide is
[docs/release/upgrade.md](docs/release/upgrade.md).

## Upgrading to 1.0.0

v1.0.0 preserves the documented v0.1–v0.9 public APIs. No public API is removed or
renamed, and no new deprecations are introduced.

```bash
uv add "klyro-core==1.0.0" "klyro-cli==1.0.0"
uv add "klyro-database==1.0.0" "klyro-infrastructure==1.0.0"
uv add "klyro-security==1.0.0" "klyro-view==1.0.0"
uv add "klyro-api==1.0.0" "klyro-vite==1.0.0"
uv add --dev "klyro-testing==1.0.0"
klyro install
klyro doctor
klyro config:check
klyro test
```

Upgrade all Klyro distributions together. Do not mix minor versions.

## Generated projects

New projects use `klyro install` and dependency bounds `>=1.0.0,<2.0.0`.
Existing projects are not rewritten automatically.

## Behavior changes

- Package metadata declares Production/Stable.
- `klyro install` is added; existing commands and options remain.
- No runtime behavior change is required for existing applications.

## Rollback

Keep the previous package set and migration state available. Review migrations
for reversibility and use a tested backup or staging copy before destructive
operations.

## Compatibility policy

- [Backward compatibility](docs/compatibility/backward-compatibility.md)
- [Deprecation policy](docs/compatibility/deprecation-policy.md)
- [Changelog](CHANGELOG.md)

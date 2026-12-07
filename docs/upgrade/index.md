# Upgrade

Klyro 1.0.0 preserves the documented v0.1–v0.9 public APIs. No public API is
removed or renamed in this release.

## Upgrade from v0.9.0

1. Upgrade all Klyro distributions together.
2. Run `klyro install` in each project.
3. Run `klyro doctor` and `klyro config:check`.
4. Run migrations with a reviewed backup/staging procedure.
5. Run the application test suite.

```bash
uv add "klyro-core==1.0.0" "klyro-cli==1.0.0"
uv add "klyro-database==1.0.0" "klyro-infrastructure==1.0.0"
uv add "klyro-security==1.0.0" "klyro-view==1.0.0"
uv add "klyro-api==1.0.0" "klyro-vite==1.0.0"
uv add --dev "klyro-testing==1.0.0"
klyro doctor
klyro config:check
klyro test
```

## Behavior changes from v0.9

- Package metadata now declares Production/Stable.
- Generated projects use `klyro install` and version `1.0.0` dependencies.
- The CLI adds `klyro install`; existing commands and options remain.
- No runtime behavior change is required for existing applications.

## Compatibility exceptions

If a security or correctness fix requires rejecting previously accepted unsafe
input, it will be documented in `CHANGELOG.md` and `RELEASE_NOTES.md` as a
compatibility exception. No such exception is introduced in 1.0.0.

## Full guide

See [Upgrade guide](../release/upgrade.md) and the
[backward compatibility policy](../compatibility/backward-compatibility.md).

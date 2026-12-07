# Deprecation Policy

Klyro deprecates public APIs before removing them. Silent removal of a documented
API is a policy violation.

## Lifecycle

1. **Announce**: document the deprecated API, replacement, and removal target in
   `CHANGELOG.md`, `RELEASE_NOTES.md`, and the relevant guide.
2. **Warn**: emit a `DeprecationWarning` at runtime where practical, or a CLI
   warning for command/option deprecations.
3. **Migrate**: provide a migration path and, where possible, a compatibility
   shim that keeps old code working.
4. **Wait**: keep the API for at least one minor release. Security-critical
   exceptions are documented explicitly.
5. **Remove**: remove only in the next major release, with an upgrade guide.

## Warning conventions

Runtime deprecations use the standard library:

```python
import warnings

warnings.warn(
    "old_helper() is deprecated; use new_helper() instead",
    DeprecationWarning,
    stacklevel=2,
)
```

Warnings must name the replacement and the removal target. They must not include
secrets or user data. Tests for deprecated behavior should assert the warning and
the compatibility behavior until removal.

## CLI deprecations

Deprecated commands or options remain functional, print a warning to stderr, and
document the replacement in `klyro <command> --help`. Removing a command is a
breaking change.

## Configuration deprecations

A deprecated configuration key is still read, with a documented replacement. If
both are present, the new key wins. The changelog states the removal version.

## Current status

v1.0.0 introduces no new deprecations. v0.1–v0.9 documented APIs remain available
under the [backward compatibility policy](backward-compatibility.md).

## Exception process

A security or correctness issue may require immediate rejection of unsafe input.
In that case:

- the change is documented as a compatibility exception;
- a migration path is published if one exists;
- the release notes identify the affected versions and impact.

# Backward Compatibility Policy

Klyro follows Semantic Versioning for its nine coordinated distributions. All
packages share one version and are tested together.

## 1.x guarantees

Within the `1.x` series, Klyro will not remove or rename a documented public API
without a deprecation period.

A public API is:

- a symbol listed in a package's `__all__`;
- a documented class, function, method, attribute, exception, or constant;
- a documented configuration key;
- a documented CLI command or option;
- a documented package namespace and import path.

The following are not public API:

- names beginning with `_`;
- private modules and implementation details not re-exported by a package;
- internal test helpers;
- SQL emitted by generated templates;
- the exact text of log messages or error details where the exception type and
  status code remain stable;
- optional live-service certification status.

## What counts as a breaking change

- Removing or renaming a public symbol.
- Changing a public function's required parameters or return contract.
- Changing exception types or HTTP status semantics.
- Changing documented configuration key meaning without an opt-in.
- Changing generated-project structure in a way that breaks documented commands.
- Removing a CLI command or option that is documented.

Additive changes are not breaking: new optional keyword arguments, new exports,
new commands, new configuration keys, and new optional packages.

## Intentional exceptions

The following may change in a minor release when required for security or
correctness, and will be documented in `CHANGELOG.md` and `RELEASE_NOTES.md`:

- security fixes that require rejecting previously accepted unsafe input;
- dependency changes required by an upstream security advisory;
- correcting behavior that contradicted documented security guarantees;
- changes to optional service adapters where the upstream service changed.

Deprecation is still preferred when a safe migration path exists.

## Compatibility testing

The repository keeps import, signature, CLI, configuration, and generated-project
tests for the documented public surface. See
`tests/integration/test_public_api.py` and the package-specific test suites.
Compatibility claims are evidence-based; absence of a test is not a guarantee.

## Versioning of coordinated packages

- All nine distributions use the same version.
- A change to one package is released with matching versions of all packages
  that depend on it.
- Do not mix `klyro-core` from one minor version with `klyro-cli` or other Klyro
  packages from another minor version.

## Python version support

`requires-python` is `>=3.11`. CI covers 3.11 and 3.12. Support for a new Python
minor version is added after its full suite passes; dropping a Python version is
a breaking change and requires a major release.

## Database and service compatibility

SQLite is certified by the default suite. PostgreSQL, MySQL, Redis, and
S3-compatible storage adapters are implemented and contract-tested but remain
uncertified without live services. See the
[compatibility matrix](index.md).

## Related

- [Deprecation policy](deprecation-policy.md)
- [Upgrade guide](../release/upgrade.md)

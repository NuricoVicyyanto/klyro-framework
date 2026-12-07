# v1.0.0 Readiness Checklist

Assessment date: **2026-12-07**. This checklist records measured evidence and
remaining limitations. It is not a formal security certification.

## Release and versioning

- [x] All nine distributions, workspace metadata, runtime constants, and generated
      projects report `1.0.0`.
- [x] Package classifiers declare `Development Status :: 5 - Production/Stable`.
- [x] Documented v0.1–v0.9 public APIs are preserved.
- [x] Backward-compatibility and deprecation policies published.
- [x] Upgrade guide and root `UPGRADE.md` published.
- [x] All nine wheels/sdists build and pass `twine check`.
- [x] Clean virtual-environment install of all wheels succeeds.
- [x] `klyro --version` reports `1.0.0` from the installed wheel set.
- [ ] All distributions are published on the target package index. Publication is
      intentionally not performed without authorization.
- [ ] Release tag created. Tagging is intentionally deferred.

## Compatibility and certification

- [x] Python 3.11 and 3.12 covered in CI configuration.
- [x] Linux CI and Windows local full-suite evidence recorded.
- [x] Evidence-based compatibility matrix published.
- [x] Generated project installs, imports, lists routes, passes tests, and passes
      configuration/doctor checks.
- [ ] Live PostgreSQL certification.
- [ ] Live MySQL certification.
- [ ] Live Redis certification for cache, queue, sessions, rate limits, reset
      tokens, and scheduler locks.
- [ ] Live S3-compatible storage certification.
- [ ] macOS CI coverage.
- [ ] Python 3.13+ CI coverage.
- [ ] Browser/Node.js support statement backed by automated tests.

## Quality gates

- [x] Full suite: **448 passed, 9 skipped**.
- [x] Source coverage: **84.38%** (test files excluded).
- [x] CI coverage floor: **80%**, enforced.
- [x] Ruff lint and format checks pass.
- [x] Strict mypy passes.
- [x] Bandit reports no unresolved findings.
- [x] pip-audit reports no known vulnerabilities for audited dependencies.
- [x] Documentation link check passes.
- [x] Public API import/signature/version tests pass.
- [x] Application lifecycle integration test passes.
- [x] Bounded-concurrency load test passes.
- [ ] CI green on the exact release commit (local equivalent passed; remote run
      depends on pushing/CI availability).
- [ ] Flaky-test and timing-sensitive test review completed.
- [ ] Dependency upper bounds reviewed for the full 1.x support window.

## Performance and scalability

- [x] Reproducible component benchmark suite and baselines.
- [x] Pre/post optimization evidence retained.
- [x] Bounded-concurrency request load test.
- [x] Queue concurrency, backpressure, cancellation, and graceful-stop tests.
- [ ] Sustained load test against a deployed ASGI server and reverse proxy.
- [ ] Multi-process/shared-backend load test.
- [ ] Long-duration memory and connection-pool soak test.
- [x] Performance envelope and non-claims documented.

## Security

- [x] Password hashing, authentication, session fixation protection, cookie
      security, CSRF, CORS, rate limiting, token expiry/revocation, reset-token
      lifecycle, upload validation, path traversal protection, trusted hosts,
      trusted proxies, redirect validation, parameterized SQL, secret handling,
      log redaction, and production error handling implemented and tested.
- [x] Security model, production checklist, and application checklist published.
- [x] `config:check --strict` and `doctor --production` fail closed.
- [x] Bandit and pip-audit run; results recorded.
- [ ] Independent security review or penetration test.
- [ ] Secret-management integration verified against a production secret manager.
- [ ] Backup/restore and incident-response rehearsal.

## Operations and observability

- [x] Structured/JSON logging with redaction.
- [x] Request/correlation IDs, metrics primitives, health registry, optional OTel
      request tracing.
- [x] Health/readiness/liveness routes in generated projects.
- [x] Graceful shutdown and resource-cleanup tests.
- [ ] Built-in metrics exposition endpoint or verified production exporter.
- [ ] Database and queue tracing spans.
- [ ] SLOs, dashboards, and alert rules validated.
- [ ] Multi-instance queue/scheduler operational runbook validated.

## Documentation and examples

- [x] Requested documentation categories exist and link to tested behavior.
- [x] API reference is generated from each package's `__all__`.
- [x] Installation, tutorial, database, auth, API, full-stack, testing,
      deployment, production, troubleshooting, plugins, and upgrade guides exist.
- [x] Documentation link check is part of the test suite.
- [x] Four reference applications exist with READMEs and tests.
- [ ] Every example is exercised against a published package set.

## Decision

**READY WITH DOCUMENTED LIMITATIONS.**

Critical release-blocking gaps found during the audit were resolved. Remaining
unchecked items are external-service certification, independent security review,
deployed multi-process load testing, and authorized publication/tagging. They are
documented rather than hidden, and automated scanning is not presented as a
substitute for a security audit.

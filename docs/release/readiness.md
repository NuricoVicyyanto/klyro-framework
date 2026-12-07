# v1.0.0 Readiness Checklist

v1.0.0 is **not started**. This checklist records what evidence exists after
v0.9.0 and what remains before a 1.0 decision. Unchecked items are gaps, not
implied commitments.

## Release and versioning

- [x] Nine sibling distributions share one version.
- [x] v0.1–v0.9 public APIs preserved; no removals.
- [x] Semantic-versioning and deprecation policy documented.
- [x] Upgrade guide published.
- [ ] All nine distributions verified on the target package index at the same
      version. Current PyPI state is incomplete: newer distributions are not yet
      published.
- [ ] Published-artifact install test from the index (not only local wheels).
- [ ] Release rollback and yank procedure rehearsed.

## Compatibility and certification

- [x] Python 3.11 and 3.12 covered in CI.
- [x] Linux CI and Windows local full-suite evidence recorded.
- [x] Evidence-based compatibility matrix published.
- [ ] Live PostgreSQL certification.
- [ ] Live MySQL certification.
- [ ] Live Redis certification for cache, queue, sessions, rate limits, reset
      tokens, and scheduler locks.
- [ ] Live S3-compatible storage certification.
- [ ] macOS CI coverage.
- [ ] Python 3.13 (and any newer supported version) CI coverage.
- [ ] Browser/Node.js support statement backed by automated tests.

## Quality gates

- [x] Full suite passes locally: 432 passed, 9 skipped (v0.9.0).
- [x] Ruff lint and format checks pass.
- [x] Strict mypy passes.
- [x] Bandit run with no unresolved findings.
- [x] pip-audit run with no known vulnerabilities at the time of measurement.
- [ ] Coverage threshold enforced in CI, not only reported.
- [ ] CI green on the exact release commit.
- [ ] Flaky-test and timing-sensitive test review completed.
- [ ] Dependency upper bounds reviewed for the 1.0 support window.

## Performance and scalability

- [x] Reproducible component benchmark suite with machine-readable output.
- [x] Pre/post optimization comparison retained.
- [x] Benchmark and regression comparison CLI.
- [ ] Sustained load test against a deployed ASGI server and reverse proxy.
- [ ] Multi-process/shared-backend load test.
- [ ] Memory and connection-pool soak test.
- [ ] Published performance envelope with explicit limits and non-claims.

## Security

- [x] CSRF, CORS, security headers, trusted hosts/proxies, rate limiting, secure
      cookies, safe redirects, Argon2id authentication, hashed API tokens, and
      deny-by-default authorization implemented and tested.
- [x] Production hardening checklist published.
- [x] `config:check --strict` and `doctor --production` fail closed.
- [ ] Independent security review or penetration test.
- [ ] Threat model reviewed for the supported deployment topologies.
- [ ] Secret-management integration documented for at least one production stack.
- [ ] Vulnerability disclosure and response process published.

## Operations and observability

- [x] Structured/JSON logging with redaction.
- [x] Request/correlation IDs, metrics primitives, health registry, optional OTel
      request tracing.
- [x] Health/readiness/liveness routes in generated projects.
- [x] Graceful-shutdown and bounded-concurrency behavior documented and tested at
      the component level.
- [ ] Built-in metrics exposition endpoint or documented production integration.
- [ ] Database and queue tracing spans.
- [ ] Documented SLOs, dashboards, and alert rules.
- [ ] Backup/restore and disaster-recovery rehearsal.
- [ ] Multi-instance queue/scheduler operational runbook validated.

## Documentation

- [x] Framework, database, infrastructure, security, frontend, API, testing,
      performance, scalability, production, observability, deployment,
      compatibility, and release documentation exists.
- [x] Generated-project landing page and quick start.
- [ ] Every documented command executed against the release artifact.
- [ ] Documentation link check in CI.
- [ ] All examples type-check or are explicitly illustrative.

## Decision gate

A 1.0 release requires every unchecked item above to be either completed or
explicitly accepted as a documented limitation with a named owner and follow-up.
Passing tests and a clean audit do not by themselves establish 1.0 readiness.

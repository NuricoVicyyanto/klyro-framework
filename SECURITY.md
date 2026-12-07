# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x | Yes |
| 0.9.x and older | Security fixes only at maintainer discretion |

Security fixes are issued for supported versions when the impact and remediation
are understood. Users are expected to upgrade all Klyro distributions together.
Mixing minor versions is not supported.

## Reporting a vulnerability

Do not open a public issue, discussion, or pull request for a vulnerability.

Use GitHub's private security advisory flow:

1. Open the repository's **Security** tab.
2. Select **Report a vulnerability**.
3. Include the affected versions, impact, reproduction steps, and a suggested fix
   if available.

If private advisories are unavailable, contact the repository maintainers
privately through GitHub before disclosing details publicly.

Reports should be made in good faith and should not include real credentials,
production data, or third-party private information. Do not test against systems
you do not own or have permission to test.

## What to include

A useful report includes:

- a concise description of the issue;
- the affected package and version;
- the runtime, operating system, and database or service adapter involved;
- steps to reproduce or a minimal proof of concept;
- the security impact and a realistic attack path;
- whether credentials, personal data, database contents, or files may be exposed;
- known mitigations or configuration requirements;
- any relevant logs with secrets removed.

Do not include real credentials, API keys, production data, public exploit
details, or third-party private information.

## Response process

Maintainers will review reports as time permits and in coordination with the
reporter. The project aims to:

1. acknowledge a valid report within three business days;
2. provide an initial assessment within seven business days;
3. agree on a remediation and disclosure timeline when a fix is required;
4. credit reporters who request attribution.

These are best-effort targets, not legal or commercial service-level agreements.
Complex reports, unavailable maintainers, or coordinated disclosure requirements
may extend the timeline.

## Disclosure policy

Please allow time for a coordinated fix before public disclosure. Maintainers
will coordinate the release of a fix, advisory, and upgrade guidance when
appropriate. If a report is declined, maintainers will explain the reasoning when
possible.

Do not publish exploit details while users are unable to update safely.

## Scope

In scope:

- SQL injection or unsafe identifier handling;
- authentication or authorization bypass;
- session fixation, CSRF, cookie, CORS, trusted host or proxy, or redirect flaws;
- API token or password reset lifecycle flaws;
- path traversal or unsafe file handling;
- secret disclosure in logs, errors, diagnostics, or generated files;
- dependency or packaging vulnerabilities in supported distributions;
- denial of service caused by a framework default or missing bound.

Out of scope:

- missing features such as OAuth2, OIDC, SAML, MFA, or SSO;
- vulnerabilities in unsupported Python versions or operating systems;
- misconfiguration that contradicts the production checklist;
- reports requiring access to a compromised host, database, or secret store;
- social engineering against maintainers or contributors;
- issues in third-party services that are not caused by Klyro.

## Security model and limitations

Klyro provides tested controls for authentication, authorization, sessions,
tokens, CSRF, CORS, rate limiting, security headers, trusted hosts and proxies,
safe redirects, upload paths, secret redaction, and production error handling.

The following limitations are documented and must not be treated as hidden
guarantees:

- Redis, PostgreSQL, MySQL, and S3 adapters are not live-certified in the release
  environment.
- In-memory sessions, rate limits, cache, queues, and scheduler locks are
  process-local.
- OAuth2, OIDC, SAML, MFA, SSO, and mail delivery are out of scope.
- No formal penetration test or independent security audit has been performed.
- Automated scanning does not establish the absence of vulnerabilities.

See the [security model](docs/security/security-model.md) and
[production checklist](docs/security/production-checklist.md).

## Safe harbor

The project will not pursue or support legal action against researchers who:

- act in good faith;
- test only systems they own or are authorized to test;
- avoid privacy violations, data destruction, and service disruption;
- report findings privately and allow reasonable time for remediation;
- follow this policy and applicable law.

This safe harbor does not authorize testing of third-party systems or services.

## Security testing guidance

- Use a local or isolated environment whenever possible.
- Do not use production credentials, customer data, or live personal data.
- Stop testing if you encounter data that does not belong to you.
- Report the minimum information needed to reproduce the issue.
- Remove secrets, tokens, cookies, and personal data from screenshots and logs.

## Automated scanning

The release pipeline runs Bandit, pip-audit, Ruff, mypy, and the test suite.
Passing scanners does not establish the absence of vulnerabilities and is not a
substitute for an independent penetration test or security review.

## Security documentation

- [Security model](docs/security/security-model.md)
- [Production checklist](docs/security/production-checklist.md)
- [Application checklist](docs/security/checklist.md)
- [Web security guide](docs/security/web-security.md)
- [Compatibility and limitations](docs/compatibility/index.md)

## Questions

Questions about this policy that do not involve sensitive information may be
raised privately with the maintainers. Do not disclose vulnerability details in
public project spaces.

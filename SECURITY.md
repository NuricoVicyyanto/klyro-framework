# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x | Yes |
| 0.9.x and older | Security fixes only at maintainer discretion |

## Reporting a vulnerability

Do not open a public issue, discussion, or pull request for a vulnerability.

Use GitHub's private security advisory flow:

1. Open the repository's **Security** tab.
2. Select **Report a vulnerability**.
3. Include affected versions, impact, reproduction steps, and a suggested fix if
   available.

If private advisories are unavailable, contact the maintainers privately through
GitHub before disclosing details publicly.

## What to include

- A concise description and affected package/version.
- Steps to reproduce or a minimal proof of concept.
- Security impact and realistic attack path.
- Whether credentials, personal data, or database contents may be exposed.
- Known mitigations.

Do not include real credentials, API keys, production data, public exploit
details, or third-party private information.

## Scope

In scope:

- SQL injection or unsafe identifier handling.
- Authentication or authorization bypass.
- Session fixation, CSRF, cookie, CORS, trusted-host/proxy, or redirect flaws.
- Token or password-reset lifecycle flaws.
- Path traversal or unsafe file handling.
- Secret disclosure in logs, errors, or generated files.
- Dependency or packaging vulnerabilities.

Out of scope:

- Missing features such as OAuth2/OIDC/SAML/MFA/SSO.
- Vulnerabilities in unsupported Python versions or operating systems.
- Misconfiguration that contradicts the production checklist.
- Reports requiring access to a compromised host, database, or secret store.

## Response

Maintainers will review reports as time permits, coordinate a fix, and credit
reporters who want attribution. Please allow time for coordinated disclosure.

## Security documentation

- [Security model](docs/security/security-model.md)
- [Production checklist](docs/security/production-checklist.md)
- [Application checklist](docs/security/checklist.md)
- [Compatibility and limitations](docs/compatibility/index.md)

## Automated scanning

The release pipeline runs Bandit, pip-audit, Ruff, mypy, and the test suite.
Passing scanners does not establish the absence of vulnerabilities and is not a
substitute for an independent penetration test or security review.

# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.3.x | Yes |
| Older versions | No |

## Reporting a vulnerability

Do not open a public issue, discussion, or pull request for a vulnerability.

Use GitHub's private security advisory flow for this repository:

1. Open the repository's **Security** tab.
2. Select **Report a vulnerability**.
3. Include affected versions, impact, reproduction steps, and a suggested fix if
   available.

If private advisories are unavailable, contact the repository maintainers
privately through GitHub before disclosing details publicly.

## What to include

- A concise description of the issue.
- Affected package and version.
- Steps to reproduce or a minimal proof of concept.
- Security impact and realistic attack path.
- Whether credentials, personal data, or database contents may be exposed.
- Any known mitigations.

## Please do not include

- Real credentials, API keys, database passwords, or production data.
- Public exploit details before a coordinated fix.
- Third-party private information.

## Scope

Security concerns include, but are not limited to:

- SQL injection or unsafe identifier handling.
- Authentication/authorization bypass in future milestones.
- Secret or credential disclosure in logs, errors, or generated files.
- Session or transaction isolation failures.
- Path traversal in generators or application loading.
- Dependency or packaging vulnerabilities.
- Production error responses exposing internal details.

## Response

Maintainers will review reports as time permits, coordinate a fix, and credit
reporters who want attribution. Please allow time for a coordinated disclosure.

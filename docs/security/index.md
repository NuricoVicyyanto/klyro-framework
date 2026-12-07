# Security

Klyro provides authentication, authorization, sessions, API tokens, password reset,
CSRF, CORS, rate limiting, security headers, trusted hosts/proxies, safe redirects,
and audit events.

## Start here

| Guide | Use it for |
| --- | --- |
| [Security model](security-model.md) | Assets, trust boundaries, controls, limitations |
| [Production checklist](production-checklist.md) | Deployment gate |
| [Authentication](authentication.md) | Passwords, sessions, tokens, reset |
| [Authorization](authorization.md) | RBAC, gates, policies, middleware |
| [Web security](web-security.md) | CSRF, CORS, headers, proxies, redirects |
| [Security checklist](checklist.md) | Full application review |

## Non-claims

Klyro does not claim a formal penetration test, zero vulnerabilities, or
certification of live Redis/S3/PostgreSQL/MySQL services. Optional adapters are
implemented and contract-tested; see the
[compatibility matrix](../compatibility/index.md).

Report vulnerabilities through the process in [SECURITY.md](../../SECURITY.md).

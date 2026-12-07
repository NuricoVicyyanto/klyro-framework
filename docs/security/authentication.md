# Authentication

`klyro-security` adds authentication to Klyro without coupling the framework to
a specific User model. It uses Argon2id, hashed API/reset tokens, async guards,
session storage adapters, and the existing container, middleware, ORM, and event
systems.

```bash
pip install "klyro-security[redis]"
```

## Configuration

```python
# config/security.py
import os

CONFIG = {
    "enabled": True,
    "user_model": "app.models.user.User",
    "user_id_field": "id",
    "user_identifier_field": "email",
    "user_password_field": "password_hash",
    "user_active_field": "is_active",
    "tokens": {"store": "database", "default_lifetime": 30 * 24 * 3600},
    "session": {
        "driver": "memory",  # memory | redis
        "cookie_name": "klyro_session",
        "cookie_secure": False,  # production is forced secure
        "cookie_httponly": True,
        "cookie_same_site": "lax",
        "lifetime": 7200,
        "idle_timeout": 1800,
        "redis_url": os.getenv("REDIS_URL") or None,
    },
}
```

Register one provider:

```python
from klyro_security import SecurityServiceProvider

app.register_providers(DatabaseServiceProvider, SecurityServiceProvider)
```

`SecurityServiceProvider` registers `Auth`, `AuthManager`, `SessionManager`,
`TokenManager`, `AuthorizationManager`, `PasswordResetManager`, `UserProvider`,
`PasswordHasher`, `RateLimiter`, and `SecurityAudit`. It installs session,
authentication, CSRF, security-header, trusted-host, CORS, and rate-limit
middleware according to configuration.

A custom provider can be supplied before registration:

```python
app.container.instance(UserProvider, MyUserProvider())
app.register_provider(SecurityServiceProvider)
```

## User provider

A provider adapts the application User model to authentication. The default
`DatabaseUserProvider` reads configured fields only:

```python
from klyro_security import DatabaseUserProvider

provider = DatabaseUserProvider(
    database_manager,
    User,
    id_field="id",
    identifier_field="email",
    password_field="password_hash",
    active_field="is_active",
)
```

It uses one isolated `DatabaseSession` per operation. Implement `UserProvider`
yourself for LDAP, an external identity store, or another ORM.

## Password hashing

```python
from klyro_security import Argon2PasswordHasher

hasher = Argon2PasswordHasher()
encoded = await hasher.hash("correct horse battery staple")
assert await hasher.verify(encoded, "correct horse battery staple")
```

Hashing and verification run in worker threads, so Argon2 never blocks the event
loop. Argon2id parameters default to time cost 3, memory 64 MiB, and parallelism
4. `needs_rehash()` supports transparent upgrades after login.

## Login and logout

```python
from klyro import Request
from klyro_security import Auth

auth = app.container.resolve(Auth)


async def login(request: Request) -> dict[str, str]:
    principal = await auth.login(request, "ada@example.com", "secret")
    return {"user": principal.id}


async def logout(request: Request) -> None:
    await auth.logout(request)
```

`Auth.login()`:

- enforces the login rate limit/brute-force window;
- verifies the password with Argon2id in a thread;
- performs a dummy verification when the identifier is unknown to reduce timing
  differences;
- rejects inactive users;
- rehashes when parameters changed;
- regenerates the session identifier after authentication;
- emits `AuthenticationSucceeded` or `AuthenticationFailed`.

Invalid credentials return a generic `401 Invalid credentials`. Session login
and token login use separate guards.

## Session authentication

The session guard reads `user_id` from the server-side session. `SessionManager`
loads the session before the handler and commits/expires its cookie after the
response. Cookies are `HttpOnly`, `SameSite=Lax` by default, and become `Secure`
on HTTPS or in production.

```python
principal = await auth.authenticate(request)
if principal is None:
    ...
```

Sessions regenerate on login and on explicit privilege changes. Logout invalidates
the server record and expires the cookie. Password reset and password change
invalidate all stored sessions for that user when using the provided stores.

The in-memory session adapter is process-local. It is suitable for development,
tests, and single-process deployments only. For multiple processes or hosts, use
Redis.

## API token authentication

```python
issued = await auth.issue_token(request, principal.id, name="reporting-cli")
print(issued.raw)  # show once to the user

# Later:
principal = await auth.authenticate(request)  # Authorization: Bearer <raw>
```

Tokens are cryptographically random values in the form
`kt.<token_id>.<secret>`. Only a SHA-256 hash of the full token is stored. The
database record contains the token id, user id, name, hash, expiry, revocation
timestamp, and last use time; the raw token is never persisted.

```python
token_record = await token_manager.authenticate(raw)
await auth.revoke_token(token_record.token_id, user_id=principal.id)
await auth.manager.revoke_user_tokens(principal.id)
```

Expired and revoked tokens fail authentication. `TokenManager.cleanup()` removes
expired records. `token.store="database"` requires the `api_tokens` table;
`"memory"` is intended for development and tests.

## Password reset

```python
from klyro_security import NullResetNotifier, ResetNotifier


class MailNotifier(ResetNotifier):
    async def send(self, user, token, expires_at) -> None:
        await mailer.send_password_reset(user.email, token, expires_at)


reset_manager = app.container.resolve(PasswordResetManager)
reset_manager.notifier = MailNotifier()

# Always show the same generic response, whether or not the account exists.
await reset_manager.request(identifier)

# From the reset endpoint:
await reset_manager.confirm(raw_token, new_password)
```

Reset tokens are random, stored only as hashes, expire after 30 minutes by
default, are single-use, and are rate-limited by identifier. A successful reset
revokes API tokens, invalidates sessions, deletes other reset tokens for the
user, and emits `PasswordResetCompleted` plus `PasswordChanged`.

The package does not send email. Implement `ResetNotifier` or configure
`KLYRO_SECURITY_NOTIFIER` with an import path that resolves to a notifier class;
the application must still provide delivery infrastructure.

## Audit events

Security events integrate with `EventDispatcher` when available:

- `AuthenticationSucceeded`, `AuthenticationFailed`, `LogoutSucceeded`
- `PasswordChanged`, `PasswordResetRequested`, `PasswordResetCompleted`
- `TokenCreated`, `TokenRevoked`
- `AuthorizationDenied`, `RoleChanged`, `PermissionChanged`

Events carry user ids, guards, abilities, role/permission names, and token ids.
They never carry passwords, raw API/reset tokens, session identifiers, or cookie
values.

```python
from klyro_infrastructure import EventDispatcher
from klyro_security import AuthenticationFailed

dispatcher = app.container.resolve(EventDispatcher)
dispatcher.register(AuthenticationFailed, on_auth_failure)
```

## Security limitations

- No OAuth2 authorization server, OIDC provider, SAML, MFA, enterprise SSO, or
  built-in mail delivery.
- In-memory sessions, rate limits, reset tokens, API tokens, and RBAC are
  process-local. Do not use them for distributed production deployments.
- Database-backed token/RBAC tables require an application migration.
- Login rate limiting is identifier-based; combine it with edge/network rate
  limiting for internet-facing systems.
- This milestone is not a production security certification.

## Related guides

- [Authorization](authorization.md)
- [Web security](web-security.md)
- [Configuration](../framework/configuration.md)
- [Infrastructure](../infrastructure/index.md)

# Authentication

`klyro-security` provides Argon2id password hashing, session authentication, API
tokens, and password reset.

## Scaffold

```bash
klyro make:auth
```

This creates `config/security.py`, a User model, a provider, and a policy. Create
and apply a migration for the generated tables.

## Passwords

```python
from klyro_security import Argon2PasswordHasher

hasher = Argon2PasswordHasher()
password_hash = await hasher.hash("correct horse battery staple")
assert await hasher.verify(password_hash, "correct horse battery staple")
```

Hashing and verification run off the event loop.

## Login

```python
from klyro_security import Auth


async def login(request: Request, auth: Auth) -> Response:
    principal = await auth.login(request, "ada@example.com", "secret")
    return JSONResponse({"id": principal.id})
```

Login regenerates the session identifier, invalidates the old session, and is
rate-limited. Failed logins use a uniform error and a dummy hash for unknown
users.

## Tokens

API tokens and reset tokens are random; only hashes are stored. API tokens support
expiry, per-user revocation, and last-use tracking. Reset tokens are single-use
and expiring.

## Cookies and sessions

Sessions are server-side, expire by absolute and idle limits, and are invalidated
on logout/password change. Cookies are `HttpOnly`, `SameSite=Lax` by default, and
`Secure` on HTTPS or in production.

## Full guide

[Authentication guide](../security/authentication.md)

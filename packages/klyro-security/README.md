# klyro-security

Authentication, authorization, sessions, API tokens, password reset, CSRF,
CORS, rate limiting, and security audit events for Klyro applications.

```python
from klyro_security import Auth, SecurityServiceProvider, SessionMiddleware

app.register_provider(SecurityServiceProvider)

user = await Auth.login(request, "ada@example.com", "correct horse battery staple")
if await Auth.can(request, "users.update"):
    ...
```

The package uses Argon2id, stores only hashes for API/reset tokens, and supports
in-memory or Redis-backed sessions and rate limits. It integrates with the Klyro
ORM, container, middleware pipeline, and event dispatcher.

Redis is an optional extra: `pip install "klyro-security[redis]"`.

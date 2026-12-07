# Testing

`klyro-testing` provides in-process ASGI testing, async helpers, database
isolation, factories, dependency overrides, and diagnostics. It uses pytest and
does not introduce a second test runner.

```bash
pip install klyro-testing
```

## HTTP test client

```python
from klyro_testing import TestClient


async def test_home(app):
    async with TestClient(app) as client:
        response = await client.get("/")
        response.assert_ok()
        response.assert_header("content-type", "text/html; charset=utf-8")
```

Supported helpers:

```python
await client.get("/users")
await client.post("/users", json={"name": "Ada"})
await client.put("/users/1", json={"name": "Grace"})
await client.patch("/users/1", json={"active": True})
await client.delete("/users/1")
await client.post_form("/login", {"email": "ada@example.com"})
await client.post("/upload", files={"file": ("a.txt", b"hello", "text/plain")})
```

`TestClient` starts and stops the application lifecycle when used as an async
context manager. Set `start_app=False` when the application lifecycle is managed
by another fixture.

### Cookies and authentication

```python
await client.get("/login")
assert client.cookie("klyro_session")
client.set_bearer("api-token")
assert (await client.get("/api/me")).status_code == 200
client.clear_bearer()
```

The underlying HTTPX client retains response cookies automatically. Session
authentication is tested exactly like a browser: perform a login request, retain
the cookie, and make subsequent requests.

### Redirects and assertions

```python
response = await client.get("/old", follow_redirects=False)
response.assert_redirect("/new")
client.follow_redirects = True
response.assert_status(200)
response.assert_json({"ok": True}, subset=True)
```

## KlyroTestCase

```python
from klyro import Application
from klyro_testing import KlyroTestCase


class UserTestCase(KlyroTestCase):
    def create_app(self) -> Application:
        return Application(config={"app": {"name": "test"}})

    async def test_users(self):
        async with self.client() as client:
            assert (await client.get("/")).status_code == 200
```

`async_setup()` and `async_teardown()` hooks are available. The class is a small
helper, not a replacement for pytest fixtures.

## Pytest fixtures

Enable the optional plugin:

```python
# conftest.py
pytest_plugins = ["klyro_testing.pytest_plugin"]
```

It reads `KLYRO_TEST_APP` (default `bootstrap.app:app`) and provides `klyro_app`
and `klyro_client` fixtures. Use `running_app(app)` for explicit lifecycle
control.

## Dependency overrides

```python
from klyro_testing import override_dependency

with override_dependency(app, Mailer, FakeMailer()):
    async with TestClient(app) as client:
        await client.post("/register", json={"email": "ada@example.com"})
        assert fake_mailer.sent
```

Overrides restore the previous container binding, even when the block raises.
This is suitable for fake services, clocks, mailers, and external clients.

## Test configuration

```python
from klyro_testing import test_config

config = test_config(
    {"database": {"url": "sqlite+aiosqlite:///./storage/test.sqlite3"}},
)
```

Defaults enable testing mode, disable CSRF/rate limiting, use memory cache/queue,
and disable production-oriented cookie settings. Override them explicitly when a
test exercises those features.

## Database isolation

```python
from klyro_testing import create_test_database


async def test_repository(tmp_path):
    database = create_test_database(tmp_path)
    await database.start()
    try:
        await database.create_all()
        await database.refresh()
        async with database.session() as session:
            ...
    finally:
        await database.close()
```

Rollback-only transaction scope:

```python
async with database.transaction_scope() as session:
    await session.query(User).create(name="temporary")
# always rolled back
```

Safety rules:

- Production `APP_ENV` is rejected.
- URLs containing `prod`/`production` are rejected.
- Destructive operations on non-SQLite databases require a database name
  containing `test`.
- `refresh()` and `drop_all()` call explicit destructive safety checks.

Migration and seed helpers:

```python
database.migrate(project_root)
await database.seed([UserSeeder])
```

Database harnesses do not replace real integration tests. For PostgreSQL/MySQL,
use a dedicated test database and configure `KLYRO_TEST_POSTGRES_URL` or
`KLYRO_TEST_MYSQL_URL`.

## Factories

```python
from klyro_testing import Factory


class UserFactory(Factory[User]):
    model = User

    def definition(self, sequence: int) -> dict[str, object]:
        return {
            "email": self.fake.email(),
            "name": self.fake.name(),
            "password_hash": f"hash-{sequence}",
        }
```

```python
factory = UserFactory(seed=42)
users = factory.times(3).make()
persisted = await factory.create(session)
```

State and relationships:

```python
owner = (await UserFactory().create(session))[0]
post = (await PostFactory().for_("author", owner).state(title="Hello").create(session))[0]
```

Factories are deterministic when seeded, reuse the existing Klyro ORM, and never
commit. `create()` flushes in the supplied session; the caller owns the
transaction.

## Concurrency

`TestClient` supports concurrent requests through HTTPX. Database tests should
use separate sessions per task and respect the database's isolation behavior.
Do not share an `AsyncSession` across concurrent tasks.

## Limitations

- No custom test runner.
- No browser automation; use Playwright/Selenium separately for browser E2E.
- No built-in email/SMS mocking; use dependency overrides.
- Multipart upload parsing is handled by the application/HTTP layer, not by the
  testing package.

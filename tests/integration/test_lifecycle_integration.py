from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest

from klyro import Application, Environment, HTTPException, JSONResponse, LifecycleError, Request
from klyro_database import (
    Base,
    DatabaseManager,
    DatabaseServiceProvider,
    Mapped,
    Model,
    String,
    mapped_column,
)
from klyro_infrastructure import (
    CacheManager,
    EventDispatcher,
    HealthRegistry,
    InfrastructureServiceProvider,
    Job,
    JobContext,
    JobRegistry,
    QueueManager,
)
from klyro_security import (
    Argon2PasswordHasher,
    Auth,
    AuthorizationManager,
    InMemoryUserProvider,
    PasswordConfig,
    SecurityServiceProvider,
    UserProvider,
)
from klyro_view import ViewEngine, ViewServiceProvider


class Widget(Model):
    __tablename__ = "lifecycle_widgets"

    name: Mapped[str] = mapped_column(String(80), nullable=False)


class IntegrationState:
    def __init__(self) -> None:
        self.events: list[object] = []
        self.jobs: list[str] = []


@dataclass(slots=True)
class IntegrationJob(Job):
    value: str

    async def handle(self, context: JobContext) -> None:
        context.container.resolve(IntegrationState).jobs.append(self.value)


def _config(tmp_path: Path) -> dict[str, Any]:
    database = tmp_path / "lifecycle.sqlite3"
    (tmp_path / "resources" / "views").mkdir(parents=True)
    (tmp_path / "resources" / "views" / "page.html").write_text(
        "<h1>{{ title }}</h1>",
        encoding="utf-8",
    )
    return {
        "app": {"name": "lifecycle", "env": "testing", "key": "test-only-key"},
        "server": {"host": "127.0.0.1", "port": "8000"},
        "database": {
            "default": "default",
            "connections": {"default": {"url": f"sqlite+aiosqlite:///{database}"}},
        },
        "cache": {
            "default": "default",
            "stores": {"default": {"driver": "memory", "default_ttl": "60"}},
        },
        "queue": {"driver": "memory", "poll_interval": "0.001"},
        "storage": {
            "default": "local",
            "disks": {"local": {"driver": "local", "root": str(tmp_path / "storage")}},
        },
        "view": {"base_path": str(tmp_path)},
        "assets": {"base_path": str(tmp_path)},
        "security": {
            "enabled": True,
            "csrf": {"enabled": False},
            "rate_limit": {"enabled": False},
            "session": {"cookie_secure": False},
        },
    }


async def test_full_application_lifecycle_integration(tmp_path: Path) -> None:
    environment = Environment(profile="testing", environ={})
    app = Application(config=_config(tmp_path), environment=environment)
    users = InMemoryUserProvider()
    hasher = Argon2PasswordHasher(
        PasswordConfig(time_cost=1, memory_cost=8192, parallelism=1, hash_len=16, salt_len=8)
    )
    user = await users.add("ada@example.com", await hasher.hash("correct horse battery staple"))
    app.container.instance(UserProvider, users)
    app.container.instance(IntegrationState, IntegrationState())
    app.register_providers(
        DatabaseServiceProvider,
        InfrastructureServiceProvider,
        ViewServiceProvider,
        SecurityServiceProvider,
    )

    state = app.container.resolve(IntegrationState)
    dispatcher = app.container.resolve(EventDispatcher)
    dispatcher.register(object, state.events.append)
    app.container.resolve(JobRegistry).register(IntegrationJob)

    await app.start()
    database = app.container.resolve(DatabaseManager)
    async with database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with database.transaction() as session:
        await session.query(Widget).create(name="lifecycle")

    auth = app.container.resolve(Auth)
    authorization = app.container.resolve(AuthorizationManager)
    queue = app.container.resolve(QueueManager)

    @app.post("/login")
    async def login(request: Request) -> JSONResponse:
        principal = await auth.login(request, "ada@example.com", "correct horse battery staple")
        return JSONResponse({"id": str(principal.id)})

    @app.get("/me")
    async def me(request: Request) -> JSONResponse:
        principal = await auth.user(request)
        return JSONResponse({"id": None if principal is None else str(principal.id)})

    @app.get("/protected")
    async def protected(request: Request) -> JSONResponse:
        await auth.authorize(request, "admin.access")
        return JSONResponse({"ok": True})

    @app.get("/widget")
    async def widget() -> JSONResponse:
        async with database.session() as session:
            item = await session.query(Widget).first()
        return JSONResponse({"name": None if item is None else item.name})

    @app.get("/cache")
    async def cache_route() -> JSONResponse:
        store = app.container.resolve(CacheManager).store()
        await store.set("lifecycle", {"ok": True}, ttl=30)
        return JSONResponse({"value": await store.get("lifecycle")})

    @app.get("/event")
    async def event_route() -> JSONResponse:
        await dispatcher.dispatch("lifecycle-event")
        return JSONResponse({"events": len(state.events)})

    @app.get("/job")
    async def job_route() -> JSONResponse:
        await queue.dispatch(IntegrationJob("done"))
        await queue.work(once=True)
        return JSONResponse({"jobs": state.jobs})

    @app.get("/view")
    async def view_route() -> JSONResponse:
        return JSONResponse(
            {
                "rendered": app.container.resolve(ViewEngine)
                .render("page.html", {"title": "Lifecycle"})
                .body.decode()
            }
        )

    @app.get("/fail")
    async def fail() -> JSONResponse:
        raise HTTPException(409, "conflict")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        assert (await client.get("/health/unknown")).status_code == 404
        assert (await client.get("/fail")).json() == {"detail": "conflict"}
        assert (await client.get("/protected")).status_code in {401, 403}
        assert (await client.get("/widget")).json() == {"name": "lifecycle"}
        assert (await client.get("/cache")).json() == {"value": {"ok": True}}
        state.events.clear()
        assert (await client.get("/event")).json() == {"events": 1}
        assert (await client.get("/job")).json() == {"jobs": ["done"]}
        assert (await client.get("/view")).json() == {"rendered": "<h1>Lifecycle</h1>"}

        login = await client.post("/login")
        assert login.status_code == 200
        expected_user_id = users.user_id(user)
        assert login.json()["id"] == expected_user_id
        assert "klyro_session" in client.cookies

        assert (await client.get("/me")).json() == {"id": expected_user_id}
        assert (await client.get("/protected")).status_code in {401, 403}
        await authorization.create_role("admin")
        await authorization.create_permission("admin.access")
        await authorization.grant_permission("admin", "admin.access")
        await authorization.assign_role(expected_user_id, "admin")
        assert (await client.get("/protected")).json() == {"ok": True}

    report = await app.container.resolve(HealthRegistry).check()
    assert report.healthy is True
    await app.shutdown()
    assert app.is_stopped
    assert not app.is_started
    with pytest.raises(LifecycleError):
        await app.start()

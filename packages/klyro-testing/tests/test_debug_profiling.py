from __future__ import annotations

from pathlib import Path

from klyro import Application, Request
from klyro_database import Mapped, Model, String, mapped_column
from klyro_infrastructure import InMemoryMetrics
from klyro_testing import (
    DebugMiddleware,
    ProfileReport,
    ProfilingMiddleware,
    SQLQueryProfiler,
    create_test_database,
    format_exception,
    inspect_container,
    inspect_middleware,
    inspect_routes,
    profile_job,
    redact_headers,
    redact_mapping,
    safe_config,
    snapshot_request,
)


class ProfileWidget(Model):
    __tablename__ = "profile_widgets"

    name: Mapped[str] = mapped_column(String(120), nullable=False)


def test_debug_redaction_and_inspection(tmp_path: Path) -> None:
    app = Application(
        config={
            "app": {"name": "debug"},
            "database": {"url": "sqlite+aiosqlite:///./test.db", "password": "secret"},
        }
    )

    redacted = redact_mapping(
        {
            "name": "visible",
            "password": "hidden",
            "nested": {"api_token": "hidden", "value": 1},
        }
    )
    assert redacted["password"] == "***REDACTED***"
    assert redacted["nested"]["api_token"] == "***REDACTED***"
    assert redacted["nested"]["value"] == 1
    assert (
        redact_mapping({"url": "postgresql+asyncpg://user:supersecret@localhost/app"})["url"]
        == "postgresql+asyncpg://user:***REDACTED***@localhost/app"
    )
    assert redact_headers({"Authorization": "Bearer x", "Cookie": "a=b", "Accept": "json"}) == {
        "Authorization": "***REDACTED***",
        "Cookie": "***REDACTED***",
        "Accept": "json",
    }

    request = Request(
        path="/users",
        headers={"authorization": "Bearer x", "cookie": "session=1"},
        state={"request_id": "r1"},
    )
    snapshot = snapshot_request(request)
    assert snapshot["headers"]["authorization"] == "***REDACTED***"
    assert snapshot["headers"]["cookie"] == "***REDACTED***"
    assert snapshot["request_id"] == "r1"

    assert safe_config(app)["app"]["name"] == "debug"
    assert "password" not in safe_config(app)
    assert format_exception(RuntimeError("secret")) == "Internal Server Error"
    assert "RuntimeError" in format_exception(RuntimeError("debug"), debug=True)

    @app.get("/x", name="x")
    async def x() -> dict[str, str]:
        return {}

    assert inspect_routes(app)[0].name == "x"
    assert inspect_container(app)  # Config/Application/Container bindings
    assert inspect_middleware(app) == ()


async def test_debug_middleware_disabled_and_enabled() -> None:
    disabled = DebugMiddleware()
    request = Request(path="/")
    response = await disabled.handle(request, lambda req: _ok())
    assert "x-debug-mode" not in response.headers

    enabled = DebugMiddleware(enabled=True)
    request = Request(path="/", headers={"authorization": "Bearer secret"})
    response = await enabled.handle(request, lambda req: _ok())
    assert response.headers["x-debug-mode"] == "1"
    assert request.state["debug_request"]["headers"]["authorization"] == "***REDACTED***"


async def _ok() -> object:
    from klyro import Response

    return Response("ok")


def test_sql_profiler_slow_and_duplicate_detection(tmp_path: Path) -> None:
    database = create_test_database(tmp_path)
    profiler = SQLQueryProfiler(slow_ms=0.0001, n_plus_one_threshold=2)
    import asyncio

    async def run() -> None:
        await database.start()
        try:
            await database.create_all(models=[ProfileWidget])
            profiler.attach(database.manager)
            for index in range(3):
                async with database.session() as session:
                    await session.query(ProfileWidget).where(ProfileWidget.id == index).get()
            assert profiler.count == 3
            assert profiler.slow
            assert profiler.duplicates
        finally:
            profiler.detach()
            await database.close()

    asyncio.run(run())


async def test_profiling_middleware_and_job(tmp_path: Path) -> None:
    database = create_test_database(tmp_path)
    await database.start()
    await database.create_all(models=[ProfileWidget])
    metrics = InMemoryMetrics()
    middleware = ProfilingMiddleware(
        enabled=True,
        database=database.manager,
        metrics=metrics,
        slow_ms=0.0001,
        n_plus_one_threshold=2,
    )
    request = Request(path="/widgets")

    async def handler(req: Request) -> object:
        from klyro import Response

        async with database.session() as session:
            await session.query(ProfileWidget).get()
        return Response("ok")

    try:
        response = await middleware.handle(request, handler)
        assert response.status_code == 200
        report = request.state["profile"]
        assert isinstance(report, ProfileReport)
        assert report.query_count >= 1
        assert "Server-Timing" in response.headers
        assert metrics.snapshot().histograms
    finally:
        await database.close()

    async with profile_job("job", memory=True) as profile:
        pass
    assert profile.duration_ms >= 0
    assert profile.to_dict()["name"] == "job"

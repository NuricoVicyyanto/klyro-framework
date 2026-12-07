from __future__ import annotations

import asyncio

import pytest

from klyro import Application, Request


async def test_request_body_limit_for_embedded_and_asgi_requests() -> None:
    app = Application(config={"server": {"max_body_size": 4}})
    response = await app.handle_request(Request(method="POST", path="/", body=b"12345"))
    assert response.status_code == 413
    assert app.max_body_size == 4

    messages: list[dict[str, object]] = []

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"12345", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        messages.append(message)

    await app(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [],
            "query_string": b"",
            "http_version": "1.1",
            "scheme": "http",
            "client": ("127.0.0.1", 1),
        },
        receive,
        send,  # type: ignore[arg-type]
    )
    assert messages[0]["status"] == 413  # type: ignore[index]


async def test_request_timeout_returns_504() -> None:
    app = Application(config={"server": {"request_timeout": 0.01}})

    @app.get("/slow")
    async def slow() -> dict[str, bool]:
        await asyncio.sleep(0.05)
        return {"ok": True}

    response = await app.handle_request(Request(path="/slow"))
    assert response.status_code == 504
    assert app.request_timeout == 0.01


async def test_max_concurrent_requests_bounds_pipeline() -> None:
    app = Application(config={"server": {"max_concurrent_requests": 1}})
    started = asyncio.Event()
    release = asyncio.Event()
    second_started = asyncio.Event()

    @app.get("/one")
    async def one() -> dict[str, bool]:
        started.set()
        await release.wait()
        return {"ok": True}

    @app.get("/two")
    async def two() -> dict[str, bool]:
        second_started.set()
        return {"ok": True}

    first = asyncio.create_task(app.handle_request(Request(path="/one")))
    await asyncio.wait_for(started.wait(), timeout=1)
    assert app.active_requests == 1
    second = asyncio.create_task(app.handle_request(Request(path="/two")))
    await asyncio.sleep(0.01)
    assert second_started.is_set() is False
    release.set()
    await asyncio.wait_for(first, timeout=1)
    await asyncio.wait_for(second, timeout=1)
    assert app.active_requests == 0


async def test_cancelled_request_releases_concurrency_slot() -> None:
    app = Application(config={"server": {"max_concurrent_requests": 1}})
    started = asyncio.Event()

    @app.get("/hold")
    async def hold() -> dict[str, bool]:
        started.set()
        await asyncio.sleep(30)
        return {"ok": True}

    @app.get("/fast")
    async def fast() -> dict[str, bool]:
        return {"ok": True}

    task = asyncio.create_task(app.handle_request(Request(path="/hold")))
    await asyncio.wait_for(started.wait(), timeout=1)
    assert app.active_requests == 1
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert app.active_requests == 0
    response = await asyncio.wait_for(
        app.handle_request(Request(path="/fast")),
        timeout=1,
    )
    assert response.status_code == 200


async def test_invalid_request_limits_are_rejected() -> None:
    with pytest.raises(ValueError, match="positive"):
        Application(config={"server": {"max_body_size": 0}})
    with pytest.raises(ValueError, match="positive"):
        Application(config={"server": {"request_timeout": -1}})

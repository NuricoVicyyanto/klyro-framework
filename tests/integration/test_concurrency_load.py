from __future__ import annotations

import asyncio

import httpx

from klyro import Application, JSONResponse


async def test_bounded_concurrency_under_load() -> None:
    app = Application(config={"server": {"max_concurrent_requests": 8}})
    lock = asyncio.Lock()
    active = 0
    maximum = 0

    @app.get("/work")
    async def work() -> JSONResponse:
        nonlocal active, maximum
        async with lock:
            active += 1
            maximum = max(maximum, active)
        await asyncio.sleep(0.005)
        async with lock:
            active -= 1
        return JSONResponse({"ok": True})

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        responses = await asyncio.gather(
            *(client.get("/work") for _ in range(100)),
        )

    assert all(response.status_code == 200 for response in responses)
    assert all(response.json() == {"ok": True} for response in responses)
    assert maximum <= 8
    assert maximum >= 2
    assert app.active_requests == 0

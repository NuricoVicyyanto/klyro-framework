from __future__ import annotations

import asyncio
import io
from pathlib import Path

import pytest

from klyro import Application, JSONResponse, RedirectResponse, Request, Response, TextResponse
from klyro.exceptions import NotFoundError
from klyro_testing import TestClient, TestClientError


def _app() -> Application:
    app = Application()

    @app.get("/", name="home")
    async def home() -> TextResponse:
        return TextResponse("home")

    @app.get("/json")
    async def json_route() -> JSONResponse:
        return JSONResponse({"ok": True, "items": [1, 2]})

    @app.post("/json")
    async def json_echo(request: Request) -> JSONResponse:
        return JSONResponse({"received": request.json()})

    @app.post("/form")
    async def form_echo(request: Request) -> JSONResponse:
        return JSONResponse({"form": request.form()})

    @app.post("/upload")
    async def upload(request: Request) -> JSONResponse:
        return JSONResponse(
            {"size": len(request.body), "type": request.headers.get("content-type")}
        )

    @app.get("/cookie")
    async def cookie() -> Response:
        response = Response("cookie")
        response.headers.append("Set-Cookie", "session=abc123; Path=/; HttpOnly")
        return response

    @app.get("/auth")
    async def auth(request: Request) -> JSONResponse:
        return JSONResponse({"authorization": request.headers.get("authorization")})

    @app.get("/redirect")
    async def redirect() -> RedirectResponse:
        return RedirectResponse("/")

    @app.get("/missing")
    async def missing() -> Response:
        raise NotFoundError()

    return app


async def test_client_methods_json_form_files_headers_cookies_and_redirects(tmp_path: Path) -> None:
    app = _app()
    async with TestClient(app) as client:
        assert app.is_started is True
        home = await client.get("/")
        home.assert_ok().assert_header("content-type", "text/plain; charset=utf-8")
        assert home.text == "home"

        assert (await client.post_json("/json", {"a": 1})).assert_json({"received": {"a": 1}})
        assert (await client.post_form("/form", {"a": "1"})).assert_json({"form": {"a": "1"}})
        files = {"file": ("hello.txt", io.BytesIO(b"hello"), "text/plain")}
        uploaded = await client.post("/upload", files=files)
        uploaded.assert_ok()
        assert uploaded.json()["size"] > len(b"hello")
        assert "multipart/form-data" in uploaded.json()["type"]

        assert (await client.get("/json", headers={"X-Test": "1"})).assert_json(
            {"ok": True, "items": [1, 2]}
        )
        cookie = await client.get("/cookie")
        assert cookie.cookies.get("session") == "abc123"
        assert client.cookie("session") == "abc123"
        assert (await client.get("/auth")).json()["authorization"] is None
        client.set_bearer("token")
        assert (await client.get("/auth")).json()["authorization"] == "Bearer token"
        client.clear_bearer()

        redirect = await client.get("/redirect", follow_redirects=False)
        redirect.assert_redirect("/")
        followed = await client.get("/redirect", follow_redirects=True)
        followed.assert_ok()

        (await client.get("/missing")).assert_status(404)
        assert client.url_for("home") == "/"


async def test_client_lifecycle_and_errors() -> None:
    app = _app()
    client = TestClient(app)
    with pytest.raises(TestClientError, match="not started"):
        client.cookie("x")

    async with TestClient(app) as started:
        assert started.app.is_started is True

    assert app.is_stopped is True
    with pytest.raises(TestClientError, match="requires a Klyro Application"):
        TestClient(object())  # type: ignore[arg-type]


async def test_client_concurrent_requests() -> None:
    app = _app()
    async with TestClient(app) as client:
        responses = await asyncio.gather(*(client.get("/json") for _ in range(20)))
    assert all(response.status_code == 200 for response in responses)

from __future__ import annotations

import json
from pathlib import Path

import pytest

from klyro import Request, Response
from klyro.exceptions import NotFoundError
from klyro_view import (
    AssetConfig,
    AssetManager,
    FileResponse,
    HTMLResponse,
    StaticFilesMiddleware,
    ViteAssets,
)


async def _body(response: Response) -> bytes:
    if isinstance(response, FileResponse):
        chunks = [chunk async for chunk in response.body_iterator]
        return b"".join(chunks)
    return response.body


async def test_static_files_mime_cache_etag_and_security(tmp_path: Path) -> None:
    css = tmp_path / "resources" / "assets" / "css"
    css.mkdir(parents=True)
    (css / "app.css").write_text("body{color:red}", encoding="utf-8")
    assets = AssetManager(AssetConfig(base_path=str(tmp_path), cache_max_age=120))
    middleware = StaticFilesMiddleware(assets)

    async def next_handler(request: Request) -> Response:
        raise AssertionError("static request should not reach the handler")

    request = Request(path="/static/css/app.css")
    response = await middleware.handle(request, next_handler)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")
    assert response.headers["cache-control"] == "public, max-age=120"
    assert await _body(response) == b"body{color:red}"

    etag = response.headers["etag"]
    cached = await middleware.handle(
        Request(path="/static/css/app.css", headers={"if-none-match": etag}),
        next_handler,
    )
    assert cached.status_code == 304

    with pytest.raises(NotFoundError):
        await middleware.handle(Request(path="/static/missing.css"), next_handler)
    with pytest.raises(NotFoundError):
        await middleware.handle(Request(path="/static/../secret"), next_handler)
    with pytest.raises(Exception, match="Method Not Allowed"):
        await middleware.handle(Request(method="POST", path="/static/css/app.css"), next_handler)

    passthrough = await middleware.handle(Request(path="/"), lambda request: _ok())
    assert passthrough.status_code == 200


async def _ok() -> Response:
    return Response("ok")


async def test_asset_build_manifest_and_vite_adapter(tmp_path: Path) -> None:
    source = tmp_path / "resources" / "assets" / "css"
    source.mkdir(parents=True)
    (source / "app.css").write_text("body{}", encoding="utf-8")
    manager = AssetManager(AssetConfig(base_path=str(tmp_path)))
    assert manager.url("css/app.css") == "/static/css/app.css"
    manifest = manager.build()
    hashed = manifest["css/app.css"]
    assert hashed.startswith("css/app.")
    assert manager.url("css/app.css") == f"/static/{hashed}"
    assert json.loads(manager.manifest_path.read_text(encoding="utf-8")) == manifest

    vite_manifest = tmp_path / "public" / "build" / "manifest.json"
    vite_manifest.parent.mkdir(parents=True)
    vite_manifest.write_text(
        json.dumps({"resources/js/app.js": {"file": "assets/app-123.js"}}),
        encoding="utf-8",
    )
    vite = ViteAssets(manifest=vite_manifest)
    assert vite.url("resources/js/app.js") == "/build/assets/app-123.js"
    assert vite.url("missing.js") is None


async def test_file_response_download_headers(tmp_path: Path) -> None:
    path = tmp_path / "report.txt"
    path.write_text("report", encoding="utf-8")
    response = FileResponse(path, filename="my report.txt", download=True)
    assert response.headers["content-type"].startswith("text/plain")
    assert "attachment" in response.headers["content-disposition"]
    assert await _body(response) == b"report"


async def test_html_response_media_type() -> None:
    response = HTMLResponse("<h1>Hello</h1>", status_code=201, headers={"X-Test": "1"})
    assert response.status_code == 201
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers["x-test"] == "1"


async def test_application_streams_file_response(tmp_path: Path) -> None:
    from klyro import Application

    path = tmp_path / "stream.txt"
    path.write_text("streamed body", encoding="utf-8")
    app = Application()

    @app.get("/file")
    async def file() -> FileResponse:
        return FileResponse(path, media_type="text/plain")

    messages: list[dict[str, object]] = []

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/file",
        "headers": [],
        "query_string": b"",
        "http_version": "1.1",
        "scheme": "http",
        "client": ("127.0.0.1", 1234),
    }
    await app(scope, receive, send)  # type: ignore[arg-type]
    body = b"".join(
        message.get("body", b"") for message in messages if message["type"] == "http.response.body"
    )
    assert body == b"streamed body"
    assert any(message["type"] == "http.response.start" for message in messages)

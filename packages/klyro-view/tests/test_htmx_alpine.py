from __future__ import annotations

from pathlib import Path

from klyro import Request, Response
from klyro_view import (
    Alpine,
    AlpineConfig,
    Form,
    Htmx,
    HtmxConfig,
    HtmxMiddleware,
    ViewConfig,
    ViewEngine,
    is_htmx,
)


def _engine(tmp_path: Path) -> ViewEngine:
    views = tmp_path / "resources" / "views"
    views.mkdir(parents=True)
    (views / "page.html").write_text("full {{ value }}", encoding="utf-8")
    (views / "partial.html").write_text("partial {{ value }}", encoding="utf-8")
    return ViewEngine(ViewConfig(base_path=str(tmp_path)))


async def test_htmx_detection_middleware_and_partial_rendering(tmp_path: Path) -> None:
    htmx = Htmx(HtmxConfig())
    request = Request(headers={"hx-request": "true"})
    assert is_htmx(request) is True
    assert htmx.is_request(request) is True
    assert is_htmx(Request()) is False

    engine = _engine(tmp_path)
    partial = htmx.render(
        request,
        engine,
        template="page.html",
        partial="partial.html",
        context={"value": "Ada"},
    )
    assert partial.body == b"partial Ada"

    full = htmx.render(
        Request(),
        engine,
        template="page.html",
        partial="partial.html",
        context={"value": "Ada"},
    )
    assert full.body == b"full Ada"

    state_request = Request(headers={"hx-request": "true"})
    middleware = HtmxMiddleware()
    response = await middleware.handle(state_request, lambda req: _ok())
    assert response.status_code == 200
    assert state_request.state["htmx"] is True


async def _ok() -> Response:
    return Response("ok")


def test_htmx_response_headers() -> None:
    htmx = Htmx(HtmxConfig())
    response = Response("ok")

    htmx.redirect(response, "/login")
    assert response.headers["hx-redirect"] == "/login"
    htmx.push_url(response, "/users?page=2")
    assert response.headers["hx-push-url"] == "/users?page=2"
    htmx.retarget(response, "#content")
    assert response.headers["hx-retarget"] == "#content"
    htmx.reswap(response, "outerHTML")
    assert response.headers["hx-reswap"] == "outerHTML"
    htmx.reselect(response, "#items")
    assert response.headers["hx-reselect"] == "#items"
    htmx.trigger(response, "saved", detail={"id": 1})
    assert response.headers["hx-trigger"] == '{"saved":{"id":1}}'
    htmx.refresh(response)
    assert response.headers["hx-refresh"] == "true"


def test_htmx_validation_error_response(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    htmx = Htmx()
    form = Form(model=None, errors={"email": ["Invalid email"]})
    response = htmx.validation_errors(
        Request(headers={"hx-request": "true"}),
        engine,
        form,  # type: ignore[arg-type]
        template="page.html",
        partial="partial.html",
        context={"value": "Ada"},
    )
    assert response.status_code == 422


def test_alpine_helpers() -> None:
    alpine = Alpine(AlpineConfig(defer=True, nonce="nonce-1"))
    tag = str(alpine.script_tag())
    assert "alpinejs" in tag
    assert "defer" in tag
    assert 'nonce="nonce-1"' in tag
    assert Alpine.data({"open": False, "label": "A"}) == '{"open":false,"label":"A"}'
    assert Alpine.expression("open = !open") == "open = !open"
    assert str(Alpine.cloak()) == "x-cloak"

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from klyro import Request
from klyro_security import InMemorySessionStore, SessionConfig, SessionManager
from klyro_view import (
    ErrorPages,
    Flash,
    Form,
    FormValidationError,
    ViewConfig,
    ViewEngine,
)


class UserForm(BaseModel):
    name: str
    age: int


async def test_form_validation_old_input_errors_and_session() -> None:
    sessions = SessionManager(SessionConfig(), InMemorySessionStore())
    request = Request(
        method="POST",
        headers={"content-type": "application/x-www-form-urlencoded"},
        body=b"name=Ada&age=bad",
    )
    session = await sessions.load(request)
    request.state["session"] = session

    form = await Form.from_request(request, UserForm)
    assert form.valid is False
    assert form.old("name") == "Ada"
    assert form.error("age") is not None
    assert session.get("_old_input") == {"name": "Ada", "age": "bad"}
    assert "_form_errors" in session.data

    with pytest.raises(FormValidationError) as error:
        await Form.validate_or_raise(request, UserForm)
    assert error.value.form.valid is False

    valid = Request(
        method="POST",
        headers={"content-type": "application/x-www-form-urlencoded"},
        body=b"name=Ada&age=42",
    )
    valid.state["session"] = session
    result = await Form.from_request(valid, UserForm)
    assert result.valid is True
    assert result.instance == UserForm(name="Ada", age=42)
    assert session.get("_old_input") is None


async def test_flash_messages_consume_once() -> None:
    request = Request()
    Flash.add(request, "Saved", level="success")
    Flash.add(request, "Check this", level="warning")
    assert len(Flash.all(request)) == 2
    assert Flash.consume(request)[0]["level"] == "success"
    assert Flash.all(request) == []

    sessions = SessionManager(SessionConfig(), InMemorySessionStore())
    session = await sessions.load(request)
    request.state["session"] = session
    Flash.add(request, "Session flash")
    assert session.get("_flash")[0]["message"] == "Session flash"
    assert Flash.consume(request)[0]["message"] == "Session flash"
    assert session.get("_flash") is None


async def test_error_pages_html_json_and_production_safety(tmp_path: Path) -> None:
    engine = ViewEngine(ViewConfig(base_path=str(tmp_path)))
    pages = ErrorPages(engine, debug=False)

    html = pages.render(
        Request(headers={"accept": "text/html"}),
        404,
        "Not Found",
    )
    assert html.status_code == 404
    assert html.headers["content-type"].startswith("text/html")
    assert "404" in html.body.decode()

    api = pages.render(Request(headers={"accept": "application/json"}), 404, "Not Found")
    assert api.status_code == 404
    assert api.body == b'{"detail":"Not Found"}'

    custom_dir = tmp_path / "resources" / "views" / "errors"
    custom_dir.mkdir(parents=True, exist_ok=True)
    (custom_dir / "404.html").write_text("<h1>Custom {{ status }}</h1>", encoding="utf-8")
    custom = pages.render(Request(headers={"accept": "text/html"}), 404, "missing")
    assert "Custom 404" in custom.body.decode()

    hidden = pages.render(Request(headers={"accept": "text/html"}), 500, "secret detail")
    assert "secret detail" not in hidden.body.decode()

    debug_pages = ErrorPages(engine, debug=True)
    shown = debug_pages.render(Request(headers={"accept": "text/html"}), 500, "debug detail")
    assert "debug detail" in shown.body.decode()


async def test_csrf_token_in_template(tmp_path: Path) -> None:
    from klyro_security import CsrfConfig, CsrfMiddleware, SessionMiddleware

    sessions = SessionManager(SessionConfig(), InMemorySessionStore())
    csrf = CsrfMiddleware(CsrfConfig(), sessions)
    (tmp_path / "resources" / "views").mkdir(parents=True)
    (tmp_path / "resources" / "views" / "form.html").write_text(
        '<input type="hidden" name="_csrf_token" value="{{ csrf_token() }}">',
        encoding="utf-8",
    )
    engine = ViewEngine(ViewConfig(base_path=str(tmp_path)))
    request = Request()

    async def handler(req: Request) -> object:
        return engine.render("form.html", request=req)

    response = await SessionMiddleware(sessions).handle(
        request,
        lambda req: csrf.handle(req, handler),  # type: ignore[arg-type]
    )
    body = response.body.decode()
    assert 'name="_csrf_token"' in body
    assert 'value=""' not in body

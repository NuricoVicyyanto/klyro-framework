from __future__ import annotations

from pathlib import Path

import pytest

from klyro import Application, Request
from klyro_view import (
    AssetConfig,
    AssetManager,
    TemplateNotFoundError,
    TemplateRenderError,
    ViewConfig,
    ViewEngine,
)


def engine(tmp_path: Path, **updates: object) -> ViewEngine:
    views = tmp_path / "resources" / "views"
    views.mkdir(parents=True, exist_ok=True)
    config = ViewConfig(base_path=str(tmp_path), **updates)  # type: ignore[arg-type]
    return ViewEngine(config)


async def test_template_inheritance_include_and_escaping(tmp_path: Path) -> None:
    views = tmp_path / "resources" / "views"
    (views / "layouts").mkdir(parents=True)
    (views / "components").mkdir()
    (views / "layouts" / "app.html").write_text(
        "<main>{% block content %}{% endblock %}</main>",
        encoding="utf-8",
    )
    (views / "components" / "badge.html").write_text(
        "<span>{{ label }}</span>",
        encoding="utf-8",
    )
    (views / "pages").mkdir()
    (views / "pages" / "home.html").write_text(
        '{% extends "layouts/app.html" %}'
        "{% block content %}"
        '{% include "components/badge.html" %}'
        "<h1>{{ title }}</h1>"
        "{% endblock %}",
        encoding="utf-8",
    )
    view = engine(tmp_path)
    response = view.render(
        "pages/home.html",
        {"title": "<script>alert(1)</script>", "label": "safe"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<main><span>safe</span>" in response.body.decode()
    assert "&lt;script&gt;" in response.body.decode()
    assert "<script>" not in response.body.decode()


async def test_filters_globals_extensions_and_auto_reload(tmp_path: Path) -> None:
    view = engine(tmp_path, extensions=("jinja2.ext.do",), auto_reload=True)
    view.add_filter("upper", lambda value: str(value).upper())
    view.add_global("site", "Klyro")
    template = tmp_path / "resources" / "views" / "live.html"
    template.write_text(
        "{{ 'hello' | upper }} {{ site }} {% set value = 1 %}{% do value %}",
        encoding="utf-8",
    )
    assert view.render("live.html").body == b"HELLO Klyro "
    template.write_text("changed", encoding="utf-8")
    assert view.render("live.html").body == b"changed"


async def test_missing_and_invalid_templates_raise_view_errors(tmp_path: Path) -> None:
    view = engine(tmp_path)
    with pytest.raises(TemplateNotFoundError, match="missing"):
        view.render("missing.html")
    (tmp_path / "resources" / "views" / "bad.html").write_text(
        "{{ missing.attribute }}",
        encoding="utf-8",
    )
    with pytest.raises(TemplateRenderError, match=r"bad\.html"):
        view.render("bad.html")


async def test_url_and_asset_helpers(tmp_path: Path) -> None:
    assets_dir = tmp_path / "resources" / "assets" / "css"
    assets_dir.mkdir(parents=True)
    (assets_dir / "app.css").write_text("body{}", encoding="utf-8")
    assets = AssetManager(AssetConfig(base_path=str(tmp_path)))
    view = ViewEngine(ViewConfig(base_path=str(tmp_path)), assets=assets)
    (tmp_path / "resources" / "views").mkdir(parents=True, exist_ok=True)
    (tmp_path / "resources" / "views" / "helpers.html").write_text(
        "{{ url('user', id=3) }} {{ asset('css/app.css') }}",
        encoding="utf-8",
    )
    app = Application()

    @app.get("/users/{id:int}", name="user")
    async def user(id: int) -> dict[str, int]:
        return {"id": id}

    request = Request()
    request.state["app"] = app
    response = view.render("helpers.html", request=request)
    assert response.body == b"/users/3 /static/css/app.css"
    assert app.url_for("user", id=3) == "/users/3"


async def test_url_helper_errors_are_predictable(tmp_path: Path) -> None:
    view = engine(tmp_path)
    (tmp_path / "resources" / "views" / "url.html").write_text(
        "{{ url('missing') }}",
        encoding="utf-8",
    )
    app = Application()
    request = Request()
    request.state["app"] = app
    with pytest.raises(TemplateRenderError):
        view.render("url.html", request=request)
    with pytest.raises(Exception, match="Unknown route"):
        app.url_for("missing")

    app.get("/users/{id:int}", lambda id: {"id": id}, name="user")
    with pytest.raises(Exception, match="Missing route parameter"):
        app.url_for("user")
    with pytest.raises(Exception, match="must be an integer"):
        app.url_for("user", id="bad")


async def test_template_cache_directory(tmp_path: Path) -> None:
    view = engine(tmp_path, cache_templates=True)
    (tmp_path / "resources" / "views" / "cached.html").write_text(
        "cached",
        encoding="utf-8",
    )
    assert view.render("cached.html").body == b"cached"
    assert (tmp_path / "storage" / "framework" / "views").is_dir()
    view.clear_cache()
    assert not (tmp_path / "storage" / "framework" / "views").exists()

"""Full-stack example with a Jinja2 view and a JSON endpoint."""

from __future__ import annotations

from pathlib import Path

from klyro import Application, JSONResponse, Request
from klyro_view import HTMLResponse, ViewConfig, ViewEngine

BASE_DIR = Path(__file__).resolve().parent
engine = ViewEngine(
    ViewConfig(
        base_path=str(BASE_DIR),
        template_dirs=("templates",),
        auto_reload=True,
        cache_templates=False,
    )
)
app = Application()


@app.get("/")
async def index(request: Request) -> HTMLResponse:
    return engine.render(
        "index.html",
        {"title": "Klyro Full Stack", "app_name": "full-stack-example"},
        request=request,
    )


@app.get("/api")
async def api() -> JSONResponse:
    return JSONResponse({"ok": True, "framework": "Klyro"})

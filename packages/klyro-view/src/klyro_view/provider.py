from __future__ import annotations

from pathlib import Path

from klyro import NextHandler, Request, Response, ServiceProvider
from klyro_view.assets import AssetManager
from klyro_view.config import AssetConfig, ViewConfig
from klyro_view.static import StaticFilesMiddleware
from klyro_view.view import View, ViewEngine

__all__ = ["ViewServiceProvider"]


def _project_root(start: Path | None = None) -> Path:
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "bootstrap" / "app.py").is_file():
            return candidate
    return current


class ViewContextMiddleware:
    def __init__(self, engine: ViewEngine) -> None:
        self.engine = engine

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        with View.use(self.engine):
            return await call_next(request)


class ViewServiceProvider(ServiceProvider):
    """Register Jinja2 views, local assets, and static file serving."""

    def register(self) -> None:
        root = _project_root()
        view_config = ViewConfig.from_config(self.app.config)
        asset_config = AssetConfig.from_config(self.app.config)
        if view_config.base_path == ".":
            view_config = view_config.model_copy(update={"base_path": str(root)})
        if asset_config.base_path == ".":
            asset_config = asset_config.model_copy(update={"base_path": str(root)})
        assets = AssetManager(asset_config)
        engine = ViewEngine(view_config, assets=assets)
        View.configure(engine)
        self.app.container.instance(ViewConfig, view_config)
        self.app.container.instance(AssetConfig, asset_config)
        self.app.container.instance(AssetManager, assets)
        self.app.container.instance(ViewEngine, engine)
        self.app.add_middleware(StaticFilesMiddleware(assets))
        self.app.add_middleware(ViewContextMiddleware(engine))

    async def boot(self) -> None:
        return None

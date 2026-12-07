from __future__ import annotations

from klyro import NextHandler, Request, Response
from klyro.exceptions import HTTPException, NotFoundError
from klyro_view.assets import AssetManager
from klyro_view.exceptions import AssetError
from klyro_view.responses import FileResponse

__all__ = ["StaticFilesMiddleware"]


class StaticFilesMiddleware:
    """Serve files under a configured asset prefix with safe path resolution."""

    def __init__(self, assets: AssetManager) -> None:
        self.assets = assets
        self.prefix = assets.config.url_prefix
        self.cache_max_age = assets.config.cache_max_age

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        if not self._matches(request.path):
            return await call_next(request)
        if request.method.upper() not in {"GET", "HEAD"}:
            raise HTTPException(405, "Method Not Allowed", headers={"Allow": "GET, HEAD"})
        relative = request.path[len(self.prefix) :].lstrip("/")
        try:
            path = self.assets.resolve(relative)
        except AssetError as exc:
            raise NotFoundError() from exc
        if path is None:
            raise NotFoundError()
        stat = path.stat()
        etag = f'W/"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        headers = {
            "Cache-Control": f"public, max-age={self.cache_max_age}",
            "ETag": etag,
        }
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return FileResponse(
            path,
            headers=headers,
            media_type=self.assets.content_type(path),
        )

    def _matches(self, path: str) -> bool:
        return path == self.prefix or path.startswith(f"{self.prefix}/")

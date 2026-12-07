from __future__ import annotations

import mimetypes
from collections.abc import AsyncIterator, Iterable, Mapping
from pathlib import Path
from urllib.parse import quote

import aiofiles

from klyro import Response, StreamingResponse
from klyro.http import Headers
from klyro_view.exceptions import ViewError

__all__ = ["FileResponse", "HTMLResponse", "ViewResponse"]


class HTMLResponse(Response):
    """An HTML response with a UTF-8 content type."""

    def __init__(
        self,
        content: bytes | str = b"",
        *,
        status_code: int = 200,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
    ) -> None:
        super().__init__(
            content,
            status_code=status_code,
            headers=headers,
            media_type="text/html; charset=utf-8",
        )


class FileResponse(StreamingResponse):
    """Stream a local file with optional download disposition."""

    def __init__(
        self,
        path: str | Path,
        *,
        filename: str | None = None,
        download: bool = False,
        status_code: int = 200,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
        media_type: str | None = None,
        chunk_size: int = 64 * 1024,
    ) -> None:
        self.path = Path(path)
        if not self.path.is_file():
            raise ViewError(f"File does not exist: {self.path}")
        if chunk_size < 1:
            raise ValueError("chunk_size must be positive")
        merged = Headers(headers)
        content_type = media_type or mimetypes.guess_type(self.path.name)[0]
        if content_type and "content-type" not in merged:
            merged.set("Content-Type", content_type)
        resolved_name = filename or self.path.name
        disposition = "attachment" if download else "inline"
        merged.set(
            "Content-Disposition",
            f"{disposition}; filename*=UTF-8''{quote(resolved_name)}",
        )
        super().__init__(
            self._stream(chunk_size),
            status_code=status_code,
            headers=merged,
        )

    async def _stream(self, chunk_size: int) -> AsyncIterator[bytes]:
        async with aiofiles.open(self.path, "rb") as handle:
            while True:
                chunk = await handle.read(chunk_size)
                if not chunk:
                    break
                yield bytes(chunk)


ViewResponse = HTMLResponse

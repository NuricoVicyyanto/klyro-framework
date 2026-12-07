from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterable, Mapping
from http import HTTPStatus
from typing import Any

from klyro.http.headers import Headers

__all__ = [
    "JSONResponse",
    "RedirectResponse",
    "Response",
    "StreamingResponse",
    "TextResponse",
]


class Response:
    """A complete HTTP response.

    Args:
        content: Body bytes or text. Text is UTF-8 encoded.
        status_code: HTTP status code in the 100-599 range.
        headers: Response headers. A ``Content-Type`` header is added from
            ``media_type`` only when one is not supplied explicitly.
        media_type: Optional media type, such as ``text/plain; charset=utf-8``.
    """

    def __init__(
        self,
        content: bytes | str = b"",
        *,
        status_code: int | HTTPStatus = 200,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
        media_type: str | None = None,
    ) -> None:
        code = int(status_code)
        if not 100 <= code <= 599:
            raise ValueError("Response status_code must be between 100 and 599")
        if isinstance(content, str):
            body = content.encode("utf-8")
        elif isinstance(content, bytes):
            body = content
        else:
            raise TypeError("Response content must be bytes or str")
        self.status_code = code
        self.body = body
        self.headers = Headers(headers)
        if media_type is not None and "content-type" not in self.headers:
            self.headers.set("Content-Type", media_type)

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(status_code={self.status_code}, "
            f"content_type={self.headers.get('content-type')!r}, body={self.body[:32]!r})"
        )


class StreamingResponse(Response):
    """A response whose body is produced asynchronously in chunks."""

    def __init__(
        self,
        body_iterator: AsyncIterator[bytes],
        *,
        status_code: int = 200,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
        media_type: str | None = None,
    ) -> None:
        super().__init__(
            b"",
            status_code=status_code,
            headers=headers,
            media_type=media_type,
        )
        self.body_iterator = body_iterator


class JSONResponse(Response):
    """A JSON response using compact, UTF-8 encoded serialization."""

    def __init__(
        self,
        content: Any,
        *,
        status_code: int | HTTPStatus = 200,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
    ) -> None:
        try:
            rendered = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise TypeError(f"Response content is not JSON serializable: {exc}") from exc
        super().__init__(
            rendered.encode("utf-8"),
            status_code=status_code,
            headers=headers,
            media_type="application/json",
        )


class TextResponse(Response):
    """A plain text response."""

    def __init__(
        self,
        content: str | bytes = "",
        *,
        status_code: int | HTTPStatus = 200,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
    ) -> None:
        super().__init__(
            content,
            status_code=status_code,
            headers=headers,
            media_type="text/plain; charset=utf-8",
        )


class RedirectResponse(Response):
    """A redirect response carrying a ``Location`` header."""

    def __init__(
        self,
        location: str,
        *,
        status_code: int | HTTPStatus = 302,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
    ) -> None:
        code = int(status_code)
        if not 300 <= code <= 399:
            raise ValueError("RedirectResponse status_code must be between 300 and 399")
        if not isinstance(location, str) or not location.strip():
            raise ValueError("RedirectResponse location must be a non-empty string")
        merged = Headers(headers)
        merged.set("Location", location)
        super().__init__(b"", status_code=code, headers=merged)

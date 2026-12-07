from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from klyro import Application
from klyro_testing.exceptions import TestClientError

__all__ = ["TestClient", "TestResponse"]


class TestResponse:
    """Assertion-friendly wrapper around an in-process HTTP response."""

    def __init__(self, response: httpx.Response) -> None:
        self.raw = response

    @property
    def status_code(self) -> int:
        return self.raw.status_code

    @property
    def headers(self) -> httpx.Headers:
        return self.raw.headers

    @property
    def text(self) -> str:
        return self.raw.text

    @property
    def content(self) -> bytes:
        return self.raw.content

    @property
    def cookies(self) -> httpx.Cookies:
        return self.raw.cookies

    @property
    def history(self) -> tuple[httpx.Response, ...]:
        return tuple(self.raw.history)

    @property
    def url(self) -> httpx.URL:
        return self.raw.url

    def json(self) -> Any:
        return self.raw.json()

    def assert_status(self, expected: int) -> TestResponse:
        if self.status_code != expected:
            raise AssertionError(
                f"Expected status {expected}, got {self.status_code}: {self.text[:500]}"
            )
        return self

    def assert_ok(self) -> TestResponse:
        return self.assert_status(200)

    def assert_redirect(
        self, location: str | None = None, *, status_code: int | None = None
    ) -> TestResponse:
        if status_code is not None:
            self.assert_status(status_code)
        elif self.status_code not in {301, 302, 303, 307, 308}:
            raise AssertionError(f"Expected redirect status, got {self.status_code}")
        if location is not None and self.headers.get("location") != location:
            raise AssertionError(
                f"Expected redirect to {location!r}, got {self.headers.get('location')!r}"
            )
        return self

    def assert_header(self, name: str, value: str | None = None) -> TestResponse:
        actual = self.headers.get(name)
        if actual is None:
            raise AssertionError(f"Expected header {name!r}, got none")
        if value is not None and actual != value:
            raise AssertionError(f"Expected header {name!r}={value!r}, got {actual!r}")
        return self

    def assert_json(
        self,
        expected: Any = None,
        *,
        subset: bool = False,
    ) -> TestResponse:
        try:
            data = self.json()
        except ValueError as exc:
            raise AssertionError(f"Response is not valid JSON: {self.text[:500]}") from exc
        if expected is not None:
            if subset and isinstance(expected, Mapping) and isinstance(data, Mapping):
                for key, value in expected.items():
                    if data.get(key) != value:
                        raise AssertionError(
                            f"Expected JSON[{key!r}]={value!r}, got {data.get(key)!r}"
                        )
            elif data != expected:
                raise AssertionError(f"Expected JSON {expected!r}, got {data!r}")
        return self


class TestClient:
    """In-process ASGI test client with lifecycle and cookie support."""

    __test__ = False

    def __init__(
        self,
        app: Application,
        *,
        base_url: str = "http://testserver",
        raise_app_exceptions: bool = True,
        follow_redirects: bool = False,
        start_app: bool = True,
    ) -> None:
        if not isinstance(app, Application):
            raise TestClientError("TestClient requires a Klyro Application")
        self.app = app
        self.base_url = base_url
        self.raise_app_exceptions = raise_app_exceptions
        self.follow_redirects = follow_redirects
        self.start_app = start_app
        self.headers: dict[str, str] = {}
        self._client: httpx.AsyncClient | None = None
        self._owns_lifecycle = False

    async def __aenter__(self) -> TestClient:
        await self.start()
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.close()

    async def start(self) -> None:
        if self._client is not None:
            return
        if self.start_app and not self.app.is_started:
            await self.app.start()
            self._owns_lifecycle = True
        transport = httpx.ASGITransport(
            app=self.app,
            raise_app_exceptions=self.raise_app_exceptions,
        )
        self._client = httpx.AsyncClient(
            transport=transport,
            base_url=self.base_url,
            follow_redirects=self.follow_redirects,
            headers=self.headers or None,
        )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        if self._owns_lifecycle and not self.app.is_stopped:
            await self.app.shutdown()
            self._owns_lifecycle = False

    def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise TestClientError("TestClient is not started; use 'async with TestClient(app)'")
        return self._client

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        data: Mapping[str, Any] | None = None,
        files: Mapping[str, Any] | Sequence[tuple[str, Any]] | None = None,
        headers: Mapping[str, str] | None = None,
        cookies: Mapping[str, str] | None = None,
        content: bytes | str | None = None,
        follow_redirects: bool | None = None,
    ) -> TestResponse:
        client = self._ensure_client()
        response = await client.request(
            method,
            path,
            params=params,
            json=json,
            data=data,
            files=files,
            headers=headers,
            cookies=dict(cookies) if cookies is not None else None,
            content=content,
            follow_redirects=self.follow_redirects
            if follow_redirects is None
            else follow_redirects,
        )
        return TestResponse(response)

    async def get(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.request("GET", path, **kwargs)

    async def post(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.request("POST", path, **kwargs)

    async def put(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.request("PUT", path, **kwargs)

    async def patch(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.request("PATCH", path, **kwargs)

    async def delete(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.request("DELETE", path, **kwargs)

    async def options(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.request("OPTIONS", path, **kwargs)

    async def head(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.request("HEAD", path, **kwargs)

    async def get_json(self, path: str, **kwargs: Any) -> TestResponse:
        return await self.get(path, **kwargs)

    async def post_json(self, path: str, payload: Any, **kwargs: Any) -> TestResponse:
        return await self.post(path, json=payload, **kwargs)

    async def post_form(self, path: str, data: Mapping[str, Any], **kwargs: Any) -> TestResponse:
        return await self.post(path, data=data, **kwargs)

    def cookie(self, name: str) -> str | None:
        return self._ensure_client().cookies.get(name)

    @property
    def cookies(self) -> httpx.Cookies:
        return self._ensure_client().cookies

    def set_cookie(self, name: str, value: str) -> None:
        self._ensure_client().cookies.set(name, value)

    def clear_cookies(self) -> None:
        self._ensure_client().cookies.clear()

    def set_bearer(self, token: str) -> None:
        self.headers["Authorization"] = f"Bearer {token}"
        if self._client is not None:
            self._client.headers["Authorization"] = f"Bearer {token}"

    def clear_bearer(self) -> None:
        self.headers.pop("Authorization", None)
        if self._client is not None:
            self._client.headers.pop("Authorization", None)

    def url_for(self, route_name: str, **params: str | int) -> str:
        return self.app.url_for(route_name, **params)

from __future__ import annotations

from uuid import uuid4

from klyro import NextHandler, Request, Response


class RequestIdMiddleware:
    """Attach a request ID to the request state and response headers."""

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        request_id = request.headers.get("x-request-id") or uuid4().hex
        request.state["request_id"] = request_id
        response = await call_next(request)
        response.headers.set("X-Request-ID", request_id)
        return response

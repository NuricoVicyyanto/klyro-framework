from __future__ import annotations

import base64
import hashlib
import hmac
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar, cast
from urllib.parse import urlencode

from pydantic import BaseModel, Field

from klyro import Request
from klyro_api.exceptions import InvalidCursorError, PaginationError
from klyro_api.resources import ResourceCollection
from klyro_database import QueryBuilder

__all__ = [
    "CursorPage",
    "CursorPaginator",
    "OffsetPage",
    "OffsetPaginator",
    "PageParams",
]

T = TypeVar("T")


def _link(path: str, params: Mapping[str, Any]) -> str:
    cleaned = {
        key: value
        for key, value in params.items()
        if value is not None and not (isinstance(value, str) and value == "")
    }
    query = urlencode(cleaned, doseq=True)
    return f"{path}?{query}" if query else path


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    per_page: int | None = Field(default=None, ge=1)

    @classmethod
    def from_request(cls, request: Request) -> PageParams:
        page = request.query_params.get("page", "1")
        per_page = request.query_params.get("per_page")
        try:
            return cls(page=int(page), per_page=None if per_page is None else int(per_page))
        except (TypeError, ValueError) as exc:
            raise PaginationError("page and per_page must be integers") from exc


@dataclass(frozen=True, slots=True)
class OffsetPage(Generic[T]):
    items: Sequence[T]
    total: int
    page: int
    per_page: int
    path: str = ""

    @property
    def pages(self) -> int:
        return 0 if self.total == 0 else (self.total + self.per_page - 1) // self.per_page

    @property
    def has_next(self) -> bool:
        return self.page < self.pages

    @property
    def has_previous(self) -> bool:
        return self.page > 1

    @property
    def meta(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "page": self.page,
            "per_page": self.per_page,
            "pages": self.pages,
            "has_next": self.has_next,
            "has_previous": self.has_previous,
        }

    @property
    def links(self) -> dict[str, str]:
        if not self.path:
            return {}
        values = {
            "self": _link(self.path, {"page": self.page, "per_page": self.per_page}),
            "first": _link(self.path, {"page": 1, "per_page": self.per_page}),
            "last": _link(
                self.path,
                {"page": max(1, self.pages), "per_page": self.per_page},
            ),
        }
        if self.has_previous:
            values["prev"] = _link(
                self.path,
                {"page": self.page - 1, "per_page": self.per_page},
            )
        if self.has_next:
            values["next"] = _link(
                self.path,
                {"page": self.page + 1, "per_page": self.per_page},
            )
        return values

    def to_dict(self, resource: type[Any] | None = None) -> dict[str, Any]:
        if resource is None:
            return {
                "data": list(self.items),
                "meta": self.meta,
                "links": self.links,
            }
        return ResourceCollection(
            resource,
            self.items,
            meta=self.meta,
            links=self.links,
        ).to_dict()


class OffsetPaginator:
    def __init__(self, *, default_per_page: int = 20, max_per_page: int = 100) -> None:
        if default_per_page < 1 or max_per_page < 1 or default_per_page > max_per_page:
            raise PaginationError("Invalid offset pagination limits")
        self.default_per_page = default_per_page
        self.max_per_page = max_per_page

    def validate(self, *, page: int, per_page: int | None) -> tuple[int, int]:
        if page < 1:
            raise PaginationError("page must be at least 1")
        resolved = self.default_per_page if per_page is None else per_page
        if resolved < 1:
            raise PaginationError("per_page must be at least 1")
        return page, min(resolved, self.max_per_page)

    async def paginate(
        self,
        query: QueryBuilder[Any],
        *,
        page: int = 1,
        per_page: int | None = None,
        path: str = "",
    ) -> OffsetPage[Any]:
        resolved_page, resolved_per_page = self.validate(page=page, per_page=per_page)
        total = await query.count()
        items = (
            await query.limit(resolved_per_page)
            .offset((resolved_page - 1) * resolved_per_page)
            .get()
        )
        return OffsetPage(
            items=items,
            total=total,
            page=resolved_page,
            per_page=resolved_per_page,
            path=path,
        )


@dataclass(frozen=True, slots=True)
class _Cursor:
    value: Any
    resource_id: Any
    direction: Literal["after", "before"]


@dataclass(frozen=True, slots=True)
class CursorPage(Generic[T]):
    items: Sequence[T]
    per_page: int
    next_cursor: str | None = None
    previous_cursor: str | None = None
    path: str = ""
    limit: int | None = None

    @property
    def meta(self) -> dict[str, Any]:
        return {
            "per_page": self.per_page,
            "has_next": self.next_cursor is not None,
            "has_previous": self.previous_cursor is not None,
            "next_cursor": self.next_cursor,
            "previous_cursor": self.previous_cursor,
        }

    @property
    def links(self) -> dict[str, str]:
        if not self.path:
            return {}
        values: dict[str, str] = {}
        if self.next_cursor:
            values["next"] = _link(
                self.path,
                {"cursor": self.next_cursor, "limit": self.limit},
            )
        if self.previous_cursor:
            values["prev"] = _link(
                self.path,
                {"cursor": self.previous_cursor, "limit": self.limit},
            )
        return values

    def to_dict(self, resource: type[Any] | None = None) -> dict[str, Any]:
        if resource is None:
            return {
                "data": list(self.items),
                "meta": self.meta,
                "links": self.links,
            }
        return ResourceCollection(
            resource,
            self.items,
            meta=self.meta,
            links=self.links,
        ).to_dict()


class CursorPaginator:
    """Signed keyset pagination with deterministic ordering."""

    def __init__(
        self,
        model: type[Any],
        *,
        secret: str,
        order_field: str = "id",
        direction: Literal["asc", "desc"] = "asc",
        default_per_page: int = 20,
        max_per_page: int = 100,
        id_field: str = "id",
    ) -> None:
        if not secret:
            raise PaginationError("Cursor pagination requires a signing secret")
        if direction not in ("asc", "desc"):
            raise PaginationError("Cursor direction must be 'asc' or 'desc'")
        if default_per_page < 1 or max_per_page < 1:
            raise PaginationError("Invalid cursor pagination limits")
        if not hasattr(model, order_field) or not hasattr(model, id_field):
            raise PaginationError("Cursor fields must exist on the model")
        self.model = model
        self.secret = secret.encode("utf-8")
        self.order_field = order_field
        self.direction = direction
        self.default_per_page = default_per_page
        self.max_per_page = max_per_page
        self.id_field = id_field

    def encode(self, value: Any, resource_id: Any, *, direction: str = "after") -> str:
        payload = json.dumps(
            {"v": value, "id": resource_id, "d": direction},
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
        token = base64.urlsafe_b64encode(payload).rstrip(b"=")
        signature = hmac.new(self.secret, token, hashlib.sha256).digest()
        encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=")
        return f"{token.decode('ascii')}.{encoded_signature.decode('ascii')}"

    def decode(self, cursor: str) -> _Cursor:
        try:
            token, signature = cursor.split(".", 1)
            expected = hmac.new(
                self.secret,
                token.encode("ascii"),
                hashlib.sha256,
            ).digest()
            supplied = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
            if not hmac.compare_digest(expected, supplied):
                raise InvalidCursorError()
            raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
            data = json.loads(raw)
            direction = data.get("d", "after")
            if direction not in ("after", "before"):
                raise InvalidCursorError()
            return _Cursor(
                value=self._coerce(self.order_field, data["v"]),
                resource_id=self._coerce(self.id_field, data["id"]),
                direction=direction,
            )
        except InvalidCursorError:
            raise
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            raise InvalidCursorError() from exc

    async def paginate(
        self,
        query: QueryBuilder[Any],
        *,
        cursor: str | None = None,
        limit: int | None = None,
        path: str = "",
    ) -> CursorPage[Any]:
        resolved_limit = self.default_per_page if limit is None else limit
        if resolved_limit < 1:
            raise PaginationError("limit must be at least 1")
        resolved_limit = min(resolved_limit, self.max_per_page)
        decoded = None if cursor is None else self.decode(cursor)
        order_column = getattr(self.model, self.order_field)
        id_column = getattr(self.model, self.id_field)
        ascending = (self.direction == "asc") != (
            decoded is not None and decoded.direction == "before"
        )

        if decoded is not None:
            if ascending:
                condition = (order_column > decoded.value) | (
                    (order_column == decoded.value) & (id_column > decoded.resource_id)
                )
            else:
                condition = (order_column < decoded.value) | (
                    (order_column == decoded.value) & (id_column < decoded.resource_id)
                )
            query = query.where(condition)

        query = (
            query.order_by(
                order_column,
                direction="asc" if ascending else "desc",
            )
            .order_by(
                id_column,
                direction="asc" if ascending else "desc",
            )
            .limit(resolved_limit + 1)
        )
        rows = list(await query.get())
        has_more = len(rows) > resolved_limit
        rows = rows[:resolved_limit]
        if decoded is not None and decoded.direction == "before":
            rows.reverse()

        next_cursor = None
        previous_cursor = None
        if rows:
            if has_more or (decoded is not None and decoded.direction == "before"):
                last = rows[-1]
                next_cursor = self.encode(
                    self._value(last, self.order_field),
                    self._value(last, self.id_field),
                    direction="after",
                )
            if decoded is not None:
                first = rows[0]
                previous_cursor = self.encode(
                    self._value(first, self.order_field),
                    self._value(first, self.id_field),
                    direction="before",
                )
        return CursorPage(
            items=rows,
            per_page=resolved_limit,
            next_cursor=next_cursor,
            previous_cursor=previous_cursor,
            path=path,
            limit=resolved_limit,
        )

    def _value(self, item: Any, field: str) -> Any:
        return getattr(item, field)

    def _coerce(self, field: str, value: Any) -> Any:
        column = getattr(self.model, field, None)
        type_ = getattr(getattr(column, "type", None), "python_type", None)
        if type_ in (str, int, float, bool):
            try:
                return cast(Any, type_)(value)
            except (TypeError, ValueError) as exc:
                raise InvalidCursorError() from exc
        if type_ is datetime and isinstance(value, str):
            try:
                return datetime.fromisoformat(value)
            except ValueError as exc:
                raise InvalidCursorError() from exc
        if type_ is date and isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError as exc:
                raise InvalidCursorError() from exc
        return value

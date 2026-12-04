from __future__ import annotations

from collections.abc import Iterator, Mapping
from urllib.parse import parse_qsl

__all__ = ["QueryParams"]


class QueryParams(Mapping[str, str]):
    """An immutable, multi-value view of a URL query string.

    Mapping access returns the last value for repeated keys; :meth:`get_all`
    returns every value in source order.
    """

    __slots__ = ("_items",)

    def __init__(self, query_string: str = "") -> None:
        self._items: tuple[tuple[str, str], ...] = tuple(
            parse_qsl(query_string, keep_blank_values=True, strict_parsing=False)
        )

    def get_all(self, name: str) -> list[str]:
        """Return every value for ``name`` in source order."""
        return [value for key, value in self._items if key == name]

    def __getitem__(self, name: str) -> str:
        for key, value in reversed(self._items):
            if key == name:
                return value
        raise KeyError(name)

    def __iter__(self) -> Iterator[str]:
        seen: set[str] = set()
        for key, _ in self._items:
            if key not in seen:
                seen.add(key)
                yield key

    def __len__(self) -> int:
        return len({key for key, _ in self._items})

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and any(key == name for key, _ in self._items)

    def to_dict(self) -> dict[str, str]:
        """Return a plain dictionary using the last value for repeated keys."""
        return dict(self._items)

    def __repr__(self) -> str:
        return f"QueryParams({self._items!r})"

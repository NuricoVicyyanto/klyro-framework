from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping

__all__ = ["Headers"]

_HEADER_NAME = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")


def _validate(name: str, value: str) -> None:
    if not isinstance(name, str) or not _HEADER_NAME.fullmatch(name):
        raise ValueError(f"Invalid HTTP header name: {name!r}")
    if not isinstance(value, str):
        raise TypeError(f"HTTP header {name!r} value must be a string")
    if "\r" in name or "\n" in name or "\r" in value or "\n" in value:
        raise ValueError(f"HTTP header {name!r} contains a forbidden newline")


class Headers(Mapping[str, str]):
    """An ordered, case-insensitive, multi-value header mapping.

    Mapping access joins multiple values with ``", "``. Use :meth:`get_all` to
    inspect repeated headers individually. Header names keep the casing of their
    first occurrence while lookups remain case-insensitive.
    """

    __slots__ = ("_items",)

    def __init__(
        self,
        headers: Mapping[str, str] | Iterable[tuple[str, str]] | Headers | None = None,
    ) -> None:
        self._items: list[tuple[str, str]] = []
        if headers is None:
            return
        if isinstance(headers, Headers):
            self._items = list(headers._items)
            return
        items = headers.items() if isinstance(headers, Mapping) else headers
        for name, value in items:
            self.append(name, value)

    def get_all(self, name: str) -> list[str]:
        """Return every value registered for ``name`` (case-insensitive)."""
        lowered = name.lower()
        return [value for key, value in self._items if key.lower() == lowered]

    def append(self, name: str, value: str) -> None:
        """Append a header, preserving an existing value with the same name."""
        _validate(name, value)
        self._items.append((name, value))

    def set(self, name: str, value: str) -> None:
        """Replace every existing value for ``name`` with a single value."""
        _validate(name, value)
        lowered = name.lower()
        self._items = [(key, item) for key, item in self._items if key.lower() != lowered]
        self._items.append((name, value))

    def remove(self, name: str) -> None:
        """Remove all values for ``name``; missing headers are ignored."""
        lowered = name.lower()
        self._items = [(key, value) for key, value in self._items if key.lower() != lowered]

    def copy(self) -> Headers:
        """Return an independent copy."""
        return Headers(self)

    def to_list(self) -> list[tuple[str, str]]:
        """Return the ordered header list, including duplicates."""
        return list(self._items)

    def to_asgi(self) -> list[tuple[bytes, bytes]]:
        """Encode headers for an ASGI response message."""
        return [(name.encode("latin-1"), value.encode("latin-1")) for name, value in self._items]

    def __getitem__(self, name: str) -> str:
        values = self.get_all(name)
        if not values:
            raise KeyError(name)
        return ", ".join(values)

    def __iter__(self) -> Iterator[str]:
        seen: set[str] = set()
        for name, _ in self._items:
            lowered = name.lower()
            if lowered not in seen:
                seen.add(lowered)
                yield name

    def __len__(self) -> int:
        return len({name.lower() for name, _ in self._items})

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and any(key.lower() == name.lower() for key, _ in self._items)

    def __repr__(self) -> str:
        return f"Headers({self._items!r})"

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeAlias

from klyro.exceptions import RouteError

__all__ = ["Handler", "Route", "RouteMatch"]

Handler: TypeAlias = Callable[..., Any]
PathValues: TypeAlias = Mapping[str, str | int]

_PARAMETER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([A-Za-z_]+))?\}")
_METHOD = re.compile(r"^[A-Z]+$")
_CONVERTERS: dict[str, tuple[str, Callable[[str], str | int]]] = {
    "str": (r"[^/]+", str),
    "int": (r"\d+", int),
}


def normalize_path(path: str) -> str:
    """Validate a route path and normalize its trailing slash."""
    if not isinstance(path, str) or not path:
        raise RouteError("Route paths must be non-empty strings")
    if not path.startswith("/"):
        raise RouteError(f"Route paths must start with '/': {path!r}")
    if "?" in path or "#" in path:
        raise RouteError(f"Route paths cannot contain query strings or fragments: {path!r}")
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return path


def _compile_path(path: str) -> tuple[re.Pattern[str], dict[str, Callable[[str], str | int]]]:
    parts: list[str] = ["^"]
    converters: dict[str, Callable[[str], str | int]] = {}
    position = 0

    for match in _PARAMETER.finditer(path):
        literal = path[position : match.start()]
        if "{" in literal or "}" in literal:
            raise RouteError(f"Malformed route parameter in {path!r}")
        parts.append(re.escape(literal))

        name, converter_name = match.group(1), match.group(2) or "str"
        if name in converters:
            raise RouteError(f"Duplicate route parameter {name!r} in {path!r}")
        converter = _CONVERTERS.get(converter_name)
        if converter is None:
            supported = ", ".join(sorted(_CONVERTERS))
            raise RouteError(
                f"Unknown route converter {converter_name!r} in {path!r}; "
                f"supported converters: {supported}"
            )
        regex, convert = converter
        parts.append(f"(?P<{name}>{regex})")
        converters[name] = convert
        position = match.end()

    remainder = path[position:]
    if "{" in remainder or "}" in remainder:
        raise RouteError(f"Malformed route parameter in {path!r}")
    parts.append(re.escape(remainder))
    parts.append("$")
    return re.compile("".join(parts)), converters


@dataclass(frozen=True, slots=True)
class Route:
    """A single HTTP method/path registration.

    Paths support ``{name}`` string parameters and ``{name:int}`` integer
    parameters. Trailing slashes are normalized at construction time.
    """

    method: str
    path: str
    handler: Handler
    name: str | None = None
    metadata: Mapping[str, Any] | None = None
    _pattern: re.Pattern[str] = field(init=False, repr=False, compare=False)
    _converters: dict[str, Callable[[str], str | int]] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        method = self.method.strip().upper()
        if not _METHOD.fullmatch(method):
            raise RouteError(f"Invalid HTTP method: {self.method!r}")
        object.__setattr__(self, "method", method)

        path = normalize_path(self.path)
        object.__setattr__(self, "path", path)

        if not callable(self.handler):
            raise RouteError(f"Route handler for {method} {path} must be callable")
        if self.name is not None and (not isinstance(self.name, str) or not self.name):
            raise RouteError("Route names must be non-empty strings")

        pattern, converters = _compile_path(path)
        object.__setattr__(self, "_pattern", pattern)
        object.__setattr__(self, "_converters", converters)

    def match_path(self, path: str) -> dict[str, str | int] | None:
        """Return typed path parameters when ``path`` matches, else ``None``."""
        matched = self._pattern.match(path)
        if matched is None:
            return None
        values: dict[str, str | int] = {}
        for name, raw_value in matched.groupdict().items():
            converter = self._converters[name]
            values[name] = converter(raw_value)
        return values

    def __repr__(self) -> str:
        return f"Route(method={self.method!r}, path={self.path!r}, name={self.name!r})"


@dataclass(frozen=True, slots=True)
class RouteMatch:
    """A matched route plus its converted path parameters."""

    route: Route
    path_params: PathValues

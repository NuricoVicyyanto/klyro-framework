from __future__ import annotations

import re

__all__ = ["Secret", "is_secret_name"]

_MASK = "**********"
_SECRET_NAME = re.compile(
    r"(SECRET|PASSWORD|PASSWD|TOKEN|API[_-]?KEY|PRIVATE[_-]?KEY|"
    r"CREDENTIAL|ACCESS[_-]?KEY|ENCRYPTION[_-]?KEY)",
    re.IGNORECASE,
)


def is_secret_name(name: str) -> bool:
    """Return whether an environment/config key name denotes a secret."""
    return _SECRET_NAME.search(name) is not None


class Secret:
    """A string value that masks itself in repr/str output.

    Use :meth:`reveal` at the point where the raw value is required. Logging or
    printing a ``Secret`` never exposes its contents.
    """

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        if not isinstance(value, str):
            raise TypeError("Secret values must be strings")
        self._value = value

    def reveal(self) -> str:
        """Return the raw secret value."""
        return self._value

    def __str__(self) -> str:
        return _MASK

    def __repr__(self) -> str:
        return f"Secret({_MASK!r})"

    def __bool__(self) -> bool:
        return bool(self._value)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Secret):
            return self._value == other._value
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._value)

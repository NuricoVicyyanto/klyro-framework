from __future__ import annotations

from typing import Any, Literal, TypeAlias

from sqlalchemy.orm import relationship
from sqlalchemy.sql.schema import Table

__all__ = [
    "LoadStrategy",
    "belongs_to",
    "has_many",
    "has_one",
    "many_to_many",
]

LoadStrategy: TypeAlias = Literal[
    "select",
    "selectin",
    "joined",
    "subquery",
    "raise",
    "noload",
]

_LOAD_STRATEGIES = frozenset({"select", "selectin", "joined", "subquery", "raise", "noload"})


def _relationship(
    target: str,
    *,
    uselist: bool | None,
    back_populates: str | None,
    load: LoadStrategy,
    foreign_keys: Any,
    secondary: str | Table | None = None,
    **kwargs: Any,
) -> Any:
    if load not in _LOAD_STRATEGIES:
        supported = ", ".join(sorted(_LOAD_STRATEGIES))
        raise ValueError(f"Unsupported relationship load strategy {load!r}; supported: {supported}")
    return relationship(
        target,
        uselist=uselist,
        back_populates=back_populates,
        lazy=load,
        foreign_keys=foreign_keys,
        secondary=secondary,
        **kwargs,
    )


def belongs_to(
    target: str,
    *,
    back_populates: str | None = None,
    foreign_keys: Any = None,
    load: LoadStrategy = "selectin",
    **kwargs: Any,
) -> Any:
    """Define a many-to-one relationship with eager loading by default."""
    return _relationship(
        target,
        uselist=False,
        back_populates=back_populates,
        load=load,
        foreign_keys=foreign_keys,
        **kwargs,
    )


def has_one(
    target: str,
    *,
    back_populates: str | None = None,
    foreign_keys: Any = None,
    load: LoadStrategy = "selectin",
    **kwargs: Any,
) -> Any:
    """Define a one-to-one relationship with eager loading by default."""
    return _relationship(
        target,
        uselist=False,
        back_populates=back_populates,
        load=load,
        foreign_keys=foreign_keys,
        **kwargs,
    )


def has_many(
    target: str,
    *,
    back_populates: str | None = None,
    foreign_keys: Any = None,
    load: LoadStrategy = "selectin",
    **kwargs: Any,
) -> Any:
    """Define a one-to-many relationship with eager loading by default."""
    return _relationship(
        target,
        uselist=True,
        back_populates=back_populates,
        load=load,
        foreign_keys=foreign_keys,
        **kwargs,
    )


def many_to_many(
    target: str,
    *,
    secondary: str | Table,
    back_populates: str | None = None,
    foreign_keys: Any = None,
    load: LoadStrategy = "selectin",
    **kwargs: Any,
) -> Any:
    """Define a many-to-many relationship with eager loading by default."""
    return _relationship(
        target,
        uselist=True,
        back_populates=back_populates,
        load=load,
        foreign_keys=foreign_keys,
        secondary=secondary,
        **kwargs,
    )

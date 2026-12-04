from __future__ import annotations

import base64
from collections.abc import Collection, Mapping
from datetime import UTC, date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, Integer, func, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

__all__ = ["Base", "Model", "registered_models"]


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, Enum):
        return _json_safe(value.value)
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_safe(item) for item in value]
    return value


class Base(DeclarativeBase):
    """SQLAlchemy 2.x declarative base used by every Klyro model."""


class Model(Base):
    """Base model with an integer primary key and UTC timestamps."""

    __abstract__ = True

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
        onupdate=_utcnow,
    )

    def to_dict(
        self,
        *,
        include: Collection[str] | None = None,
        exclude: Collection[str] | None = None,
    ) -> dict[str, Any]:
        """Serialize mapped columns without implicitly loading relationships."""
        mapper = inspect(type(self))
        included = set(include) if include is not None else None
        excluded = set(exclude or ())
        values: dict[str, Any] = {}
        for attribute in mapper.column_attrs:
            key = attribute.key
            if included is not None and key not in included:
                continue
            if key in excluded:
                continue
            values[key] = _json_safe(getattr(self, key))
        return values


def registered_models() -> tuple[type[Model], ...]:
    """Return concrete Klyro models known to the shared declarative registry."""
    models: list[type[Model]] = []
    for mapper in Base.registry.mappers:
        model_type = mapper.class_
        if (
            isinstance(model_type, type)
            and issubclass(model_type, Model)
            and model_type is not Model
        ):
            models.append(model_type)
    return tuple(sorted(models, key=lambda model: f"{model.__module__}.{model.__qualname__}"))

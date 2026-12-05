from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, ClassVar, Generic, TypeVar, cast

from klyro_database.exceptions import FactoryError
from klyro_database.model import Model
from klyro_database.session import DatabaseSession

__all__ = ["Factory"]

ModelT = TypeVar("ModelT", bound=Model)


class Factory(Generic[ModelT]):
    """Base factory with deterministic sequences and seeded randomness.

    Subclasses set ``model`` and implement :meth:`definition`. Values are not
    committed; callers should use an explicit transaction.
    """

    model: ClassVar[type[ModelT]]

    __slots__ = ("_count", "_overrides", "_random", "_sequence")

    def __init__(self, *, seed: int | None = None) -> None:
        # Deterministic factory data only; never used for security decisions.
        self._random = random.Random(seed)  # nosec B311
        self._sequence = 0
        self._overrides: dict[str, Any] = {}
        self._count = 1

    @property
    def random(self) -> random.Random:
        """The deterministic random source for this factory."""
        return self._random

    def definition(self, sequence: int) -> Mapping[str, Any]:
        """Return model values for one sequence number. Subclasses override this."""
        raise NotImplementedError("Factory subclasses must implement definition()")

    def state(self, **values: Any) -> Factory[ModelT]:
        """Apply persistent value overrides."""
        self._overrides.update(values)
        return self

    def times(self, count: int) -> Factory[ModelT]:
        """Create this many models per make/create call."""
        if isinstance(count, bool) or count < 1:
            raise FactoryError("Factory count must be at least 1")
        self._count = count
        return self

    def make(self, **overrides: Any) -> list[ModelT]:
        """Build unpersisted model instances."""
        model = self._model()
        instances: list[ModelT] = []
        for _ in range(self._count):
            values = self._values(overrides)
            instances.append(model(**values))
        return instances

    async def create(self, session: DatabaseSession, **overrides: Any) -> list[ModelT]:
        """Create and flush model instances in the supplied session."""
        model = self._model()
        instances: list[ModelT] = []
        for _ in range(self._count):
            values = self._values(overrides)
            instances.append(await session.query(model).create(**values))
        return instances

    def _model(self) -> type[ModelT]:
        model = getattr(type(self), "model", None)
        if not isinstance(model, type) or not issubclass(model, Model):
            raise FactoryError(f"{type(self).__name__}.model must be a Klyro Model subclass")
        return cast(type[ModelT], model)

    def _values(self, overrides: Mapping[str, Any]) -> dict[str, Any]:
        sequence = self._sequence
        self._sequence += 1
        try:
            values = dict(self.definition(sequence))
        except NotImplementedError:
            raise
        except Exception as exc:
            raise FactoryError(f"Factory definition failed: {type(exc).__name__}: {exc}") from exc
        values.update(self._overrides)
        values.update(overrides)
        return values

from __future__ import annotations

from typing import Any, Generic, TypeVar, cast

from faker import Faker
from sqlalchemy import inspect as sa_inspect

from klyro_database import Factory as DatabaseFactory
from klyro_database import Model
from klyro_testing.exceptions import FactoryConfigurationError

__all__ = ["Factory"]

ModelT = TypeVar("ModelT", bound=Model)


class Factory(DatabaseFactory[ModelT], Generic[ModelT]):
    """Klyro factory with deterministic Faker data and relationship helpers."""

    __slots__ = ("_fake", "_seed")

    def __init__(self, *, seed: int | None = 0) -> None:
        super().__init__(seed=seed)
        self._seed = 0 if seed is None else seed
        self._fake = Faker()
        self._fake.seed_instance(self._seed)

    @property
    def fake(self) -> Faker:
        return self._fake

    def for_(self, relationship: str, parent: Any, **overrides: Any) -> Factory[ModelT]:
        """Set a relationship attribute to an existing parent instance."""
        if not relationship or not isinstance(relationship, str):
            raise FactoryConfigurationError("Relationship factories require a name")
        values = {relationship: parent}
        values.update(overrides)
        return cast(Factory[ModelT], self.state(**values))

    def many(self, count: int) -> Factory[ModelT]:
        return cast(Factory[ModelT], self.times(count))

    async def create(self, session: Any, **overrides: Any) -> list[ModelT]:
        model = self._model()
        instances: list[ModelT] = []
        for _ in range(self._count):
            values = self._values(overrides)
            values = self._resolve_relationships(model, values)
            instances.append(await session.query(model).create(**values))
        return instances

    @staticmethod
    def _resolve_relationships(model: type[Model], values: dict[str, Any]) -> dict[str, Any]:
        mapper = sa_inspect(model)
        for name, value in list(values.items()):
            relationship = mapper.relationships.get(name)
            if relationship is None:
                continue
            if value is None:
                values.pop(name)
                continue
            if relationship.direction.name == "MANYTOONE":
                for local, remote in relationship.local_remote_pairs:
                    remote_key = remote.key
                    local_key = local.key
                    if remote_key is None or local_key is None:
                        continue
                    remote_value = getattr(value, remote_key, None)
                    if remote_value is None:
                        raise FactoryConfigurationError(
                            f"Relationship {name!r} parent must be persisted before create()"
                        )
                    values[local_key] = remote_value
                values.pop(name)
            else:
                values.pop(name)
        return values

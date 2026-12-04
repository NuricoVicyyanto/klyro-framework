from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Generic, Literal, TypeVar, cast

from sqlalchemy import (
    ColumnElement,
    and_,
    false,
    func,
    inspect,
    literal,
    or_,
)
from sqlalchemy import (
    delete as sa_delete,
)
from sqlalchemy import (
    select as sa_select,
)
from sqlalchemy import (
    update as sa_update,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.orm import InstrumentedAttribute, selectinload

from klyro_database.exceptions import ConstraintError, PoolExhaustedError, QueryError
from klyro_database.model import Model
from klyro_database.session import DatabaseSession

__all__ = ["QueryBuilder"]

ModelT = TypeVar("ModelT", bound=Model)
SortDirection = Literal["asc", "desc"]


class QueryBuilder(Generic[ModelT]):
    """A chainable, parameterized query builder bound to one session and model.

    Filters use SQLAlchemy expressions, for example ``User.name == "Ada"``.
    String identifiers are accepted only for mapped columns in ``order_by``,
    ``where_in``, and ``where_null``. Values are always bound parameters.

    Writes flush but never commit. Commit/rollback is owned by explicit session
    or transaction contexts.
    """

    __slots__ = (
        "_limit",
        "_loaders",
        "_model",
        "_offset",
        "_order",
        "_predicate",
        "_selection",
        "_session",
    )

    def __init__(self, session: DatabaseSession, model: type[ModelT]) -> None:
        if not isinstance(model, type) or not issubclass(model, Model):
            raise QueryError("QueryBuilder requires a Klyro Model subclass")
        self._session = session
        self._model = model
        self._predicate: ColumnElement[bool] | None = None
        self._order: list[ColumnElement[Any]] = []
        self._limit: int | None = None
        self._offset: int | None = None
        self._selection: tuple[Any, ...] = ()
        self._loaders: list[Any] = []

    @property
    def model(self) -> type[ModelT]:
        """The model being queried."""
        return self._model

    def select(self, *entities: Any) -> QueryBuilder[ModelT]:
        """Set the projection. Empty projections are rejected."""
        if not entities:
            raise QueryError("select() requires at least one model attribute or expression")
        if any(isinstance(entity, str) for entity in entities):
            raise QueryError("select() projections cannot be raw strings")
        self._selection = tuple(entities)
        return self

    def where(self, *conditions: ColumnElement[bool]) -> QueryBuilder[ModelT]:
        """AND one or more SQLAlchemy predicate expressions."""
        group = self._condition_group(conditions)
        self._predicate = group if self._predicate is None else self._predicate & group
        return self

    def or_where(self, *conditions: ColumnElement[bool]) -> QueryBuilder[ModelT]:
        """OR a group of SQLAlchemy predicate expressions with the current filter."""
        group = self._condition_group(conditions)
        self._predicate = group if self._predicate is None else or_(self._predicate, group)
        return self

    def where_in(self, column: str | Any, values: Iterable[Any]) -> QueryBuilder[ModelT]:
        """Filter a mapped column against a parameterized set of values."""
        resolved = self._resolve_column(column)
        items = tuple(values)
        condition = false() if not items else resolved.in_(items)
        return self.where(condition)

    def where_null(self, column: str | Any, *, is_null: bool = True) -> QueryBuilder[ModelT]:
        """Filter for NULL (or non-NULL) values in a mapped column."""
        resolved = self._resolve_column(column)
        condition = resolved.is_(None) if is_null else resolved.is_not(None)
        return self.where(condition)

    def order_by(
        self,
        column: str | Any,
        *,
        direction: SortDirection = "asc",
    ) -> QueryBuilder[ModelT]:
        """Order by a mapped column in a validated direction."""
        if direction not in ("asc", "desc"):
            raise QueryError("order_by direction must be 'asc' or 'desc'")
        resolved = self._resolve_column(column)
        ordering = resolved.asc() if direction == "asc" else resolved.desc()
        self._order.append(ordering)
        return self

    def limit(self, value: int) -> QueryBuilder[ModelT]:
        """Limit the number of returned rows."""
        if isinstance(value, bool) or value < 0:
            raise QueryError("limit must be a non-negative integer")
        self._limit = value
        return self

    def offset(self, value: int) -> QueryBuilder[ModelT]:
        """Offset returned rows."""
        if isinstance(value, bool) or value < 0:
            raise QueryError("offset must be a non-negative integer")
        self._offset = value
        return self

    def eager_load(self, *paths: str) -> QueryBuilder[ModelT]:
        """Eager-load relationship paths such as ``"posts.comments"``."""
        for path in paths:
            if not path or any(not part for part in path.split(".")):
                raise QueryError("eager_load paths must be non-empty relationship names")
            self._loaders.append(self._loader_for_path(path))
        return self

    def with_options(self, *options: Any) -> QueryBuilder[ModelT]:
        """Attach SQLAlchemy loader options explicitly."""
        self._loaders.extend(options)
        return self

    async def get(self) -> list[Any]:
        """Execute the query and return all selected results."""
        statement = self._statement()
        return await self._read(statement)

    async def first(self) -> Any:
        """Return the first selected result or ``None``."""
        statement = self._statement(limit_override=1)
        values = await self._read(statement)
        return values[0] if values else None

    async def find(self, identifier: Any) -> ModelT | None:
        """Find one model by primary key (scalar or ``{column: value}`` mapping)."""
        primary_keys = tuple(inspect(self._model).primary_key)
        conditions: list[ColumnElement[bool]] = []
        if isinstance(identifier, Mapping):
            by_key = {str(key): value for key, value in identifier.items()}
            for column in primary_keys:
                key = column.key
                if key not in by_key:
                    raise QueryError(f"Missing primary key value for {key!r}")
                conditions.append(column == by_key[key])
        elif len(primary_keys) == 1:
            conditions.append(primary_keys[0] == identifier)
        else:
            raise QueryError(f"{self._model.__name__} has a composite primary key; pass a mapping")

        statement = sa_select(self._model)
        if self._predicate is not None:
            statement = statement.where(self._predicate)
        for condition in conditions:
            statement = statement.where(condition)
        if self._loaders:
            statement = statement.options(*self._loaders)
        statement = statement.limit(1)
        try:
            result = await self._session.execute(statement)
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc
        except SQLAlchemyError as exc:
            raise QueryError(f"Database query failed ({type(exc).__name__})") from exc
        return cast(ModelT | None, result.unique().scalars().first())

    async def count(self) -> int:
        """Return the number of rows matching the current filters."""
        statement = sa_select(func.count()).select_from(self._model)
        if self._predicate is not None:
            statement = statement.where(self._predicate)
        try:
            value = await self._session.scalar(statement)
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc
        except SQLAlchemyError as exc:
            raise QueryError(f"Database count failed ({type(exc).__name__})") from exc
        return int(value or 0)

    async def exists(self) -> bool:
        """Return whether at least one row matches the current filters."""
        statement = sa_select(literal(1)).select_from(self._model)
        if self._predicate is not None:
            statement = statement.where(self._predicate)
        statement = statement.limit(1)
        try:
            result = await self._session.execute(statement)
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc
        except SQLAlchemyError as exc:
            raise QueryError(f"Database exists check failed ({type(exc).__name__})") from exc
        return result.first() is not None

    async def create(self, **values: Any) -> ModelT:
        """Create, flush, and refresh one model without committing."""
        self._validate_values(values, allow_empty=True)
        instance = self._model(**values)
        self._session.add(instance)
        try:
            await self._session.flush()
            await self._session.refresh(instance)
        except IntegrityError as exc:
            raise ConstraintError("Database constraint rejected the insert") from exc
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc
        except SQLAlchemyError as exc:
            raise QueryError(f"Database insert failed ({type(exc).__name__})") from exc
        return instance

    async def update(self, **values: Any) -> int:
        """Update matching rows and return the affected row count without committing."""
        self._validate_values(values, allow_empty=False)
        statement = sa_update(self._model).values(**values)
        if self._predicate is not None:
            statement = statement.where(self._predicate)
        statement = statement.execution_options(synchronize_session=False)
        try:
            result = await self._session.execute(statement)
        except IntegrityError as exc:
            raise ConstraintError("Database constraint rejected the update") from exc
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc
        except SQLAlchemyError as exc:
            raise QueryError(f"Database update failed ({type(exc).__name__})") from exc
        return int(getattr(result, "rowcount", 0) or 0)

    async def delete(self) -> int:
        """Delete matching rows and return the affected row count without committing."""
        statement = sa_delete(self._model)
        if self._predicate is not None:
            statement = statement.where(self._predicate)
        statement = statement.execution_options(synchronize_session=False)
        try:
            result = await self._session.execute(statement)
        except IntegrityError as exc:
            raise ConstraintError("Database constraint rejected the delete") from exc
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc
        except SQLAlchemyError as exc:
            raise QueryError(f"Database delete failed ({type(exc).__name__})") from exc
        return int(getattr(result, "rowcount", 0) or 0)

    def _condition_group(self, conditions: tuple[ColumnElement[bool], ...]) -> ColumnElement[bool]:
        if not conditions:
            raise QueryError("where() requires at least one predicate")
        for condition in conditions:
            if not isinstance(condition, ColumnElement):
                raise QueryError(
                    "where() accepts SQLAlchemy predicate expressions, not raw strings"
                )
        return and_(*conditions)

    def _resolve_column(self, column: str | Any) -> InstrumentedAttribute[Any]:
        if isinstance(column, str):
            if not column or "." in column:
                raise QueryError(f"Invalid mapped column name: {column!r}")
            attribute = getattr(self._model, column, None)
            if not isinstance(attribute, InstrumentedAttribute):
                raise QueryError(f"{column!r} is not a mapped column on {self._model.__name__}")
            return attribute
        if not isinstance(column, InstrumentedAttribute):
            raise QueryError("Expected a mapped column attribute")
        return column

    def _validate_values(self, values: Mapping[str, Any], *, allow_empty: bool) -> None:
        if not values and not allow_empty:
            raise QueryError("At least one column value is required")
        valid = {attribute.key for attribute in inspect(self._model).column_attrs}
        unknown = sorted(set(values) - valid)
        if unknown:
            raise QueryError(
                f"Unknown mapped column(s) for {self._model.__name__}: {', '.join(unknown)}"
            )

    def _loader_for_path(self, path: str) -> Any:
        current_model: type[Model] = self._model
        option: Any = None
        for part in path.split("."):
            attribute = getattr(current_model, part, None)
            if not isinstance(attribute, InstrumentedAttribute):
                raise QueryError(f"{part!r} is not a relationship on {current_model.__name__}")
            relationship_property = getattr(attribute, "property", None)
            if relationship_property is None or not hasattr(relationship_property, "mapper"):
                raise QueryError(f"{part!r} is not a relationship on {current_model.__name__}")
            option = selectinload(attribute) if option is None else option.selectinload(attribute)
            current_model = relationship_property.mapper.class_
        return option

    def _statement(self, *, limit_override: int | None = None) -> Any:
        selection = self._selection or (self._model,)
        statement = sa_select(*selection)
        if self._predicate is not None:
            statement = statement.where(self._predicate)
        if self._order:
            statement = statement.order_by(*self._order)
        limit = self._limit if limit_override is None else limit_override
        if limit is not None:
            statement = statement.limit(limit)
        if self._offset is not None:
            statement = statement.offset(self._offset)
        if self._loaders:
            statement = statement.options(*self._loaders)
        return statement

    async def _read(self, statement: Any) -> list[Any]:
        try:
            result = await self._session.execute(statement)
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc
        except SQLAlchemyError as exc:
            raise QueryError(f"Database query failed ({type(exc).__name__})") from exc

        if not self._selection:
            return list(result.unique().scalars().all())
        if len(self._selection) == 1:
            return list(result.scalars().all())
        return list(result.all())

    def __repr__(self) -> str:
        return (
            f"QueryBuilder(model={self._model.__name__}, connection={self._session.connection!r})"
        )

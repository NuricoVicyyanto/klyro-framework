from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, ClassVar, Generic, TypeVar, cast

from klyro_api.exceptions import SensitiveFieldError

__all__ = ["Resource", "ResourceCollection"]

T = TypeVar("T")

_SENSITIVE_FRAGMENTS = (
    "password",
    "passwd",
    "token",
    "secret",
    "api_key",
    "private_key",
    "credential",
    "authorization",
)


def _get(resource: Any, name: str) -> Any:
    if isinstance(resource, Mapping):
        return resource.get(name)
    return getattr(resource, name, None)


def _check_sensitive(name: str) -> None:
    lowered = name.lower()
    if any(fragment in lowered for fragment in _SENSITIVE_FRAGMENTS):
        raise SensitiveFieldError(
            f"Refusing to expose sensitive field {name!r}; remove it from the resource"
        )


class Resource(Generic[T]):
    """Explicit, safe API serialization for one application resource.

    Only fields listed by the subclass are rendered. There is no automatic model
    attribute exposure.
    """

    type: ClassVar[str | None] = None
    fields: ClassVar[tuple[str, ...]] = ()
    relationships: ClassVar[Mapping[str, Any]] = {}
    computed: ClassVar[Mapping[str, Callable[[T], Any]]] = {}
    include_when: ClassVar[Mapping[str, Callable[[T], bool]]] = {}

    def __init__(self, resource: T, *, context: Mapping[str, Any] | None = None) -> None:
        self.resource = resource
        self.context = dict(context or {})

    def to_dict(
        self,
        *,
        include: Iterable[str] | None = None,
        exclude: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        selected = set(include) if include is not None else None
        excluded = set(exclude or ())
        names = tuple(dict.fromkeys((*self.fields, *self.relationships, *self.computed)))
        payload: dict[str, Any] = {}
        if self.type:
            payload["type"] = self.type

        relationship_values: dict[str, Any] = {}
        for name in names:
            if selected is not None and name not in selected:
                continue
            if name in excluded:
                continue
            _check_sensitive(name)
            predicate = self.include_when.get(name)
            if predicate is not None and not predicate(self.resource):
                continue
            if name in self.relationships:
                relationship_values[name] = self._relationship(name)
            elif name in self.computed:
                payload[name] = self.computed[name](self.resource)
            else:
                payload[name] = _get(self.resource, name)

        if relationship_values:
            payload["relationships"] = relationship_values
        meta = self.meta()
        if meta:
            payload["meta"] = dict(meta)
        return payload

    def meta(self) -> Mapping[str, Any]:
        return {}

    @classmethod
    def collection(
        cls,
        items: Sequence[T],
        *,
        meta: Mapping[str, Any] | None = None,
        links: Mapping[str, str] | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> ResourceCollection[T]:
        return ResourceCollection(
            cls,
            items,
            meta=meta,
            links=links,
            context=context,
        )

    def _relationship(self, name: str) -> Any:
        value = _get(self.resource, name)
        resource_type = cast(type[Resource[Any]], self.relationships[name])
        if value is None:
            return None
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            return [resource_type(item, context=self.context).to_dict() for item in value]
        return resource_type(value, context=self.context).to_dict()


class ResourceCollection(Generic[T]):
    """A collection of resources plus optional pagination metadata and links."""

    def __init__(
        self,
        resource: type[Resource[T]],
        items: Sequence[T],
        *,
        meta: Mapping[str, Any] | None = None,
        links: Mapping[str, str] | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> None:
        self.resource = resource
        self.items = items
        self._meta = dict(meta or {})
        self._links = dict(links or {})
        self.context = dict(context or {})

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "data": [self.resource(item, context=self.context).to_dict() for item in self.items]
        }
        if self._meta:
            payload["meta"] = self._meta
        if self._links:
            payload["links"] = self._links
        return payload

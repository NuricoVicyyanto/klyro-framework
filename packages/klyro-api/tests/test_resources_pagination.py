from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import pytest

from klyro_api import (
    CursorPaginator,
    InvalidCursorError,
    OffsetPaginator,
    Resource,
    ResourceCollection,
    SensitiveFieldError,
)
from klyro_database import Base, DatabaseManager, Integer, Mapped, Model, String, mapped_column


class Widget(Model):
    __tablename__ = "api_widgets"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(120), nullable=False, default="never")


@dataclass
class Owner:
    id: int
    name: str


@dataclass
class Item:
    id: int
    name: str
    owner: Owner
    internal: str = "hidden"


class OwnerResource(Resource[Owner]):
    type = "owners"
    fields = ("id", "name")


class ItemResource(Resource[Item]):
    type = "items"
    fields = ("id", "name")
    relationships: ClassVar = {"owner": OwnerResource}
    computed: ClassVar = {"label": lambda item: f"#{item.id} {item.name}"}
    include_when: ClassVar = {"name": lambda item: bool(item.name)}


class CollectionTestResource(Resource[Item]):
    type = "items"
    fields = ("id", "name")


async def test_resource_explicit_fields_nested_and_conditional() -> None:
    item = Item(id=7, name="Widget", owner=Owner(id=3, name="Ada"))
    payload = ItemResource(item).to_dict()

    assert payload == {
        "type": "items",
        "id": 7,
        "name": "Widget",
        "label": "#7 Widget",
        "relationships": {
            "owner": {
                "type": "owners",
                "id": 3,
                "name": "Ada",
            }
        },
    }
    assert ItemResource(item).to_dict(include={"id"}) == {"type": "items", "id": 7}
    assert "name" not in ItemResource(item).to_dict(exclude={"name"})
    assert "name" not in ItemResource(Item(id=8, name="", owner=Owner(1, "A"))).to_dict()

    collection = ResourceCollection(
        CollectionTestResource,
        [item, Item(id=8, name="Other", owner=Owner(1, "A"))],
        meta={"total": 2},
        links={"self": "/items"},
    ).to_dict()
    assert collection["meta"] == {"total": 2}
    assert collection["links"] == {"self": "/items"}
    assert len(collection["data"]) == 2
    class_collection = CollectionTestResource.collection([item]).to_dict()
    assert class_collection["data"][0]["id"] == 7


async def test_resource_refuses_sensitive_fields() -> None:
    class UnsafeResource(Resource[Item]):
        fields = ("id", "password_hash", "token", "secret_value", "api_key")

    with pytest.raises(SensitiveFieldError, match="password_hash"):
        UnsafeResource(Item(id=1, name="", owner=Owner(1, "A"))).to_dict()


async def _database(tmp_path: Path) -> DatabaseManager:
    manager = DatabaseManager.from_config({"url": f"sqlite+aiosqlite:///{tmp_path / 'api.db'}"})
    await manager.start()
    async with manager.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with manager.transaction() as session:
        for index in range(5):
            await session.query(Widget).create(
                name=f"widget-{index}",
                owner_id=1,
                password_hash="never",
            )
    return manager


async def test_offset_pagination_metadata_and_links(tmp_path: Path) -> None:
    manager = await _database(tmp_path)
    try:
        paginator = OffsetPaginator(default_per_page=2, max_per_page=3)
        async with manager.session() as session:
            page = await paginator.paginate(
                session.query(Widget).order_by(Widget.id),
                page=2,
                per_page=10,
                path="/api/widgets",
            )
        assert page.per_page == 3
        assert page.total == 5
        assert page.pages == 2
        assert page.page == 2
        assert page.has_next is False
        assert page.has_previous is True
        assert "page=1" in page.links["prev"]
        assert page.links["self"].startswith("/api/widgets?")
        assert page.meta["total"] == 5
        assert page.to_dict()["meta"]["page"] == 2
    finally:
        await manager.close()


async def test_cursor_pagination_next_previous_and_invalid_tokens(tmp_path: Path) -> None:
    manager = await _database(tmp_path)
    try:
        paginator = CursorPaginator(
            Widget,
            secret="test-secret",
            order_field="id",
            default_per_page=2,
            max_per_page=3,
        )
        async with manager.session() as session:
            first = await paginator.paginate(
                session.query(Widget),
                path="/api/widgets",
            )
        assert [item.id for item in first.items] == [1, 2]
        assert first.next_cursor is not None
        assert first.previous_cursor is None
        assert first.links["next"].startswith("/api/widgets?cursor=")

        async with manager.session() as session:
            second = await paginator.paginate(
                session.query(Widget),
                cursor=first.next_cursor,
                path="/api/widgets",
            )
        assert [item.id for item in second.items] == [3, 4]
        assert second.previous_cursor is not None

        async with manager.session() as session:
            previous = await paginator.paginate(
                session.query(Widget),
                cursor=second.previous_cursor,
                path="/api/widgets",
            )
        assert [item.id for item in previous.items] == [1, 2]

        with pytest.raises(InvalidCursorError, match="Invalid cursor"):
            paginator.decode("tampered.cursor")
        async with manager.session() as session:
            with pytest.raises(InvalidCursorError):
                await paginator.paginate(session.query(Widget), cursor="bad")
    finally:
        await manager.close()


async def test_cursor_pagination_descending_and_limits(tmp_path: Path) -> None:
    manager = await _database(tmp_path)
    try:
        paginator = CursorPaginator(
            Widget,
            secret="secret",
            direction="desc",
            default_per_page=2,
        )
        async with manager.session() as session:
            page = await paginator.paginate(session.query(Widget), limit=2)
        assert [item.id for item in page.items] == [5, 4]
        assert page.per_page == 2
        assert page.next_cursor is not None
    finally:
        await manager.close()

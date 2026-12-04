from __future__ import annotations

import pytest
from db_models import Author, Post

from klyro_database import (
    ConstraintError,
    DatabaseManager,
    Model,
    QueryBuilder,
    QueryError,
    registered_models,
)


def test_models_are_registered_and_serializable() -> None:
    author = Author(name="Ada", email="ada@example.test", nickname=None)

    assert isinstance(author, Model)
    assert "klyro_test_authors" in Author.metadata.tables
    assert Author in registered_models()
    assert Author.__table__.primary_key.columns.keys() == ["id"]

    data = author.to_dict()
    assert data["name"] == "Ada"
    assert data["email"] == "ada@example.test"
    assert data["nickname"] is None
    assert "id" in data
    assert "posts" not in data
    assert "created_at" not in author.to_dict(exclude={"created_at"})
    assert "name" not in author.to_dict(include={"email"})


async def test_query_builder_crud_and_filters(manager: DatabaseManager) -> None:
    async with manager.transaction() as session:
        ada = await session.query(Author).create(
            name="Ada", email="ada@example.test", nickname=None
        )
        grace = await session.query(Author).create(
            name="Grace", email="grace@example.test", nickname="Amazing"
        )
        linus = await session.query(Author).create(
            name="Linus", email="linus@example.test", nickname=None
        )

    assert ada.id is not None
    assert ada.created_at is not None
    assert ada.updated_at is not None

    async with manager.session() as session:
        by_name = await session.query(Author).where(Author.name == "Ada").get()
        assert [author.id for author in by_name] == [ada.id]

        or_filtered = (
            session.query(Author).where(Author.name == "Ada").or_where(Author.name == "Grace")
        )
        assert {author.name for author in await or_filtered.get()} == {"Ada", "Grace"}

        ordered = (
            await session.query(Author)
            .where_in(Author.id, [ada.id, grace.id, linus.id])
            .order_by(Author.name, direction="desc")
            .get()
        )
        assert [author.name for author in ordered] == ["Linus", "Grace", "Ada"]

        assert [
            author.name
            for author in await session.query(Author).order_by("name").limit(2).offset(1).get()
        ] == ["Grace", "Linus"]
        assert (await session.query(Author).order_by(Author.id).first()).id == ada.id
        assert (await session.query(Author).where(Author.name == "No").first()) is None
        assert (await session.query(Author).find(grace.id)).email == "grace@example.test"
        assert await session.query(Author).count() == 3
        assert await session.query(Author).where(Author.name == "Ada").exists() is True
        assert await session.query(Author).where(Author.name == "No").exists() is False

        null_nickname = await session.query(Author).where_null(Author.nickname).get()
        assert {author.name for author in null_nickname} == {"Ada", "Linus"}
        not_null = await session.query(Author).where_null(Author.nickname, is_null=False).get()
        assert [author.name for author in not_null] == ["Grace"]

    async with manager.transaction() as session:
        updated = await session.query(Author).where(Author.id == ada.id).update(nickname="A")
        assert updated == 1
        deleted = await session.query(Author).where(Author.id == linus.id).delete()
        assert deleted == 1

    async with manager.session() as session:
        assert (await session.query(Author).find(ada.id)).nickname == "A"
        assert (await session.query(Author).find(linus.id)) is None


async def test_select_projections(manager: DatabaseManager) -> None:
    async with manager.transaction() as session:
        await session.query(Author).create(name="Ada", email="ada@example.test")
        await session.query(Author).create(name="Grace", email="grace@example.test")

    async with manager.session() as session:
        names = await session.query(Author).select(Author.name).order_by(Author.name).get()
        assert names == ["Ada", "Grace"]

        first_name = await session.query(Author).select(Author.name).order_by(Author.name).first()
        assert first_name == "Ada"

        rows = await session.query(Author).select(Author.name, Author.id).order_by(Author.id).get()
        assert [(row.name, row.id) for row in rows] == [("Ada", 1), ("Grace", 2)]


async def test_unique_constraints_are_reported_and_rolled_back(manager: DatabaseManager) -> None:
    async with manager.transaction() as session:
        await session.query(Author).create(name="Ada", email="duplicate@example.test")

    with pytest.raises(ConstraintError, match="constraint"):
        async with manager.transaction() as session:
            await session.query(Author).create(name="Grace", email="duplicate@example.test")
            await session.query(Author).create(name="Lin", email="lin@example.test")

    async with manager.session() as session:
        assert await session.query(Author).count() == 1


async def test_parameterized_values_and_safe_identifiers(manager: DatabaseManager) -> None:
    hostile = "Ada'); DROP TABLE klyro_test_authors; --"
    async with manager.transaction() as session:
        created = await session.query(Author).create(
            name=hostile,
            email="hostile@example.test",
        )

    async with manager.session() as session:
        found = await session.query(Author).where(Author.name == hostile).get()
        assert [author.id for author in found] == [created.id]
        assert await session.query(Author).count() == 1

        with pytest.raises(QueryError, match="mapped column"):
            session.query(Author).order_by("name; DROP TABLE klyro_test_authors")
        with pytest.raises(QueryError, match="SQLAlchemy"):
            session.query(Author).where("name = 'x'")  # type: ignore[arg-type]
        with pytest.raises(QueryError, match="Unknown mapped"):
            await session.query(Author).where(Author.id == created.id).update(unknown="x")
        with pytest.raises(QueryError, match="select"):
            session.query(Author).select()
        with pytest.raises(QueryError, match="raw strings"):
            session.query(Author).select("name")


async def test_relationship_attributes_are_not_serialized_implicitly(
    manager: DatabaseManager,
) -> None:
    async with manager.transaction() as session:
        author = await session.query(Author).create(name="Ada", email="ada@example.test")
        await session.query(Post).create(author_id=author.id, title="One")

    async with manager.session() as session:
        loaded = await session.query(Author).find(author.id)
        assert loaded is not None
        assert [post.title for post in loaded.posts] == ["One"]
        assert "posts" not in loaded.to_dict()


def test_query_builder_requires_a_model(manager: DatabaseManager) -> None:
    with pytest.raises(QueryError, match="Model subclass"):
        QueryBuilder(manager, object)  # type: ignore[arg-type]


async def test_where_condition_validation(manager: DatabaseManager) -> None:
    async with manager.session() as session:
        with pytest.raises(QueryError, match="at least one"):
            session.query(Author).where()
        with pytest.raises(QueryError, match="direction"):
            session.query(Author).order_by(Author.name, direction="sideways")  # type: ignore[arg-type]
        with pytest.raises(QueryError, match="non-negative"):
            session.query(Author).limit(-1)
        with pytest.raises(QueryError, match="non-negative"):
            session.query(Author).offset(-1)

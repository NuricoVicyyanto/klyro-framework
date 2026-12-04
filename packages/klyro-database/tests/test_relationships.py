from __future__ import annotations

import pytest
from db_models import Author, Post, Profile, Tag

from klyro_database import DatabaseManager, QueryError


async def test_relationship_loading_and_cardinality(manager: DatabaseManager) -> None:
    async with manager.transaction() as session:
        author = await session.query(Author).create(name="Ada", email="ada@example.test")
        await session.query(Profile).create(author_id=author.id, bio="Mathematician")
        tag = await session.query(Tag).create(name="history")
        post = await session.query(Post).create(author_id=author.id, title="Notes")
        await session.flush()
        post.tags.append(tag)

    async with manager.session() as session:
        loaded = await session.query(Author).eager_load("posts.tags").find(author.id)
        assert loaded is not None
        assert loaded.profile.bio == "Mathematician"
        assert [post.title for post in loaded.posts] == ["Notes"]
        assert [tag.name for tag in loaded.posts[0].tags] == ["history"]

        loaded_post = await session.query(Post).find(loaded.posts[0].id)
        assert loaded_post is not None
        assert loaded_post.author.name == "Ada"
        assert [tag.name for tag in loaded_post.tags] == ["history"]

        loaded_tag = await session.query(Tag).find(tag.id)
        assert loaded_tag is not None
        assert [post.title for post in loaded_tag.posts] == ["Notes"]


async def test_eager_load_validation(manager: DatabaseManager) -> None:
    async with manager.session() as session:
        with pytest.raises(QueryError, match="relationship"):
            session.query(Author).eager_load("missing")
        with pytest.raises(QueryError, match="relationship"):
            session.query(Author).eager_load("name")
        with pytest.raises(QueryError, match="paths"):
            session.query(Author).eager_load("")


def test_relationship_loading_defaults_are_explicit() -> None:
    from sqlalchemy import inspect

    author_mapper = inspect(Author)
    post_mapper = inspect(Post)

    assert author_mapper.relationships["posts"].lazy == "selectin"
    assert author_mapper.relationships["profile"].uselist is False
    assert post_mapper.relationships["author"].uselist is False
    assert post_mapper.relationships["tags"].lazy == "selectin"

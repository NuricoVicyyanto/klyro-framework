from __future__ import annotations

import pytest
from sqlalchemy import Column, Integer, String, text
from sqlalchemy.exc import IntegrityError

from klyro_database import DatabaseManager, SchemaBuilder, SchemaError


async def _table_columns(manager: DatabaseManager, table: str) -> list[str]:
    async with manager.engine().connect() as connection:
        result = await connection.execute(text(f"PRAGMA table_info({table})"))
        return [str(row[1]) for row in result.fetchall()]


async def test_create_alter_index_and_drop_table(manager: DatabaseManager) -> None:
    schema = SchemaBuilder(manager)
    await schema.create_table(
        "schema_items",
        Column("id", Integer, primary_key=True),
        Column("name", String(50), nullable=False),
    )

    assert await _table_columns(manager, "schema_items") == ["id", "name"]

    await schema.add_column("schema_items", Column("body", String(200), nullable=True))
    assert await _table_columns(manager, "schema_items") == ["id", "name", "body"]

    await schema.create_index("ix_schema_items_name", "schema_items", ["name"], unique=True)
    async with manager.engine().connect() as connection:
        indexes = await connection.execute(
            text("SELECT name FROM sqlite_master WHERE type='index'")
        )
        assert "ix_schema_items_name" in {row[0] for row in indexes.fetchall()}

    await schema.drop_index("ix_schema_items_name", "schema_items")
    await schema.drop_column("schema_items", "body")
    assert await _table_columns(manager, "schema_items") == ["id", "name"]

    await schema.drop_table("schema_items")


async def test_alter_table_context_and_unique_constraints(manager: DatabaseManager) -> None:
    schema = SchemaBuilder(manager)
    await schema.create_table(
        "schema_unique",
        Column("id", Integer, primary_key=True),
        Column("code", String(20), nullable=False),
    )

    async with schema.alter_table("schema_unique") as alteration:
        await alteration.add_unique_constraint("uq_schema_unique_code", ["code"])

    async with manager.transaction() as session:
        await session.execute(text("INSERT INTO schema_unique (code) VALUES ('one')"))

    with pytest.raises(IntegrityError):
        async with manager.transaction() as session:
            await session.execute(text("INSERT INTO schema_unique (code) VALUES ('one')"))

    await schema.drop_table("schema_unique")


async def test_foreign_key_creation(manager: DatabaseManager) -> None:
    schema = SchemaBuilder(manager)
    await schema.create_table(
        "schema_parents",
        Column("id", Integer, primary_key=True),
    )
    await schema.create_table(
        "schema_children",
        Column("id", Integer, primary_key=True),
        Column("parent_id", Integer, nullable=False),
    )

    await schema.add_foreign_key(
        "fk_schema_children_parent",
        "schema_children",
        ["parent_id"],
        referent_table="schema_parents",
        referent_columns=["id"],
    )

    async with manager.engine().connect() as connection:
        result = await connection.execute(text("PRAGMA foreign_key_list(schema_children)"))
        foreign_keys = result.fetchall()
        assert any(row[2] == "schema_parents" and row[3] == "parent_id" for row in foreign_keys)

    await schema.drop_table("schema_children")
    await schema.drop_table("schema_parents")


async def test_schema_errors_and_identifier_safety(manager: DatabaseManager) -> None:
    schema = SchemaBuilder(manager)

    with pytest.raises(SchemaError, match="Invalid table"):
        await schema.create_table("bad table", Column("id", Integer, primary_key=True))
    with pytest.raises(SchemaError, match="at least one column"):
        await schema.create_table("no_columns")
    with pytest.raises(SchemaError, match="Could not drop"):
        await schema.drop_table("missing_table")
    await schema.drop_table("missing_table", if_exists=True)

    await schema.create_table(
        "schema_safe",
        Column("id", Integer, primary_key=True),
    )
    with pytest.raises(SchemaError, match="Invalid index"):
        await schema.create_index("bad index", "schema_safe", ["id"])
    await schema.drop_table("schema_safe")

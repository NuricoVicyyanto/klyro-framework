from __future__ import annotations

from pathlib import Path

from klyro_database import ForeignKey, Integer, Mapped, Model, String, mapped_column, relationship
from klyro_testing import Factory, create_test_database


class FactoryOwner(Model):
    __tablename__ = "factory_owners"

    name: Mapped[str] = mapped_column(String(120), nullable=False)


class FactoryItem(Model):
    __tablename__ = "factory_items"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("factory_owners.id"),
        nullable=False,
    )
    owner: Mapped[FactoryOwner] = relationship(FactoryOwner)


class OwnerFactory(Factory[FactoryOwner]):
    model = FactoryOwner

    def definition(self, sequence: int) -> dict[str, object]:
        return {"name": self.fake.name()}


class ItemFactory(Factory[FactoryItem]):
    model = FactoryItem

    def definition(self, sequence: int) -> dict[str, object]:
        return {"name": f"item-{sequence}"}


def test_factory_states_sequences_faker_and_relationship() -> None:
    first = OwnerFactory(seed=42)
    second = OwnerFactory(seed=42)
    assert first.fake.name() == second.fake.name()
    assert len(first.times(3).make()) == 3

    owner = OwnerFactory().make()[0]
    item = ItemFactory().for_("owner", owner).state(name="fixed").make()[0]
    assert item.name == "fixed"
    assert item.owner is owner


async def test_factory_create_with_relationship(tmp_path: Path) -> None:
    database = create_test_database(tmp_path)
    await database.start()
    try:
        await database.create_all(models=[FactoryOwner, FactoryItem])
        async with database.session() as session:
            owner = (await OwnerFactory().create(session))[0]
            item = (await ItemFactory().for_("owner", owner).create(session))[0]
            assert item.owner_id == owner.id
    finally:
        await database.close()

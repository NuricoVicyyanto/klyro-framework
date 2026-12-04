from __future__ import annotations

from sqlalchemy import Boolean, Column, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column

from klyro_database import Base, Model, belongs_to, has_many, has_one, many_to_many


class Author(Model):
    __tablename__ = "klyro_test_authors"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    nickname: Mapped[str | None] = mapped_column(String(100), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    posts: Mapped[list[Post]] = has_many("Post", back_populates="author")
    profile: Mapped[Profile] = has_one("Profile", back_populates="author")


class Profile(Model):
    __tablename__ = "klyro_test_profiles"

    author_id: Mapped[int] = mapped_column(
        ForeignKey("klyro_test_authors.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    bio: Mapped[str] = mapped_column(Text, nullable=False)

    author: Mapped[Author] = belongs_to("Author", back_populates="profile")


post_tags = Table(
    "klyro_test_post_tags",
    Base.metadata,
    Column("post_id", ForeignKey("klyro_test_posts.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("klyro_test_tags.id", ondelete="CASCADE"), primary_key=True),
)


class Post(Model):
    __tablename__ = "klyro_test_posts"

    author_id: Mapped[int] = mapped_column(
        ForeignKey("klyro_test_authors.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    author: Mapped[Author] = belongs_to("Author", back_populates="posts")
    tags: Mapped[list[Tag]] = many_to_many("Tag", secondary=post_tags, back_populates="posts")


class Tag(Model):
    __tablename__ = "klyro_test_tags"

    name: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)

    posts: Mapped[list[Post]] = many_to_many("Post", secondary=post_tags, back_populates="tags")


class FactoryUser(Model):
    __tablename__ = "klyro_test_factory_users"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)


class SeederWidget(Model):
    __tablename__ = "klyro_test_seeder_widgets"

    name: Mapped[str] = mapped_column(String(100), nullable=False)


class OptionalDriverRecord(Model):
    __tablename__ = "klyro_test_optional_driver_records"

    name: Mapped[str] = mapped_column(String(100), nullable=False)

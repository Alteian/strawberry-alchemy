from __future__ import annotations

import enum
import uuid
from datetime import date, datetime  # noqa: TC003

import pytest
import strawberry
from sqlalchemy import Boolean, Date, DateTime, Enum, Integer, String, Text, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from strawberry_alchemy import (
    BooleanFilter,
    DateFilter,
    DateTimeFilter,
    IDFilter,
    IntFilter,
    Ordering,
    StringFilter,
    filter_from_model,
    order_from_model,
)


class _Base(DeclarativeBase):
    pass


class Status(enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


class Article(_Base):
    __tablename__ = "article"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    views: Mapped[int] = mapped_column(Integer, default=0)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    published_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[Status] = mapped_column(Enum(Status))
    blob: Mapped[str | None] = mapped_column(String(16), nullable=True)


def test_filter_from_model_maps_column_types() -> None:
    article_filter = filter_from_model(Article, exclude={"blob"})
    annotations = article_filter.__annotations__
    assert annotations["title"] == StringFilter | None
    assert annotations["body"] == StringFilter | None
    assert annotations["views"] == IntFilter | None
    assert annotations["published"] == BooleanFilter | None
    assert annotations["published_on"] == DateFilter | None
    assert annotations["created_at"] == DateTimeFilter | None
    assert annotations["id"] == IDFilter | None
    assert "AND" in annotations
    assert "OR" in annotations
    assert "blob" not in annotations


def test_filter_from_model_extra_and_include() -> None:
    article_filter = filter_from_model(
        Article,
        include={"title", "views"},
        extra={"title_search": str | None},
        name="ArticleFilter",
    )
    assert article_filter.__name__ == "ArticleFilter"
    assert set(article_filter.__annotations__) >= {"title", "views", "title_search", "AND", "OR"}
    inst = article_filter(title=StringFilter(exact="hi"), title_search="x")
    assert inst.title.exact == "hi"
    assert inst.title_search == "x"


def test_filter_from_model_include_missing_raises() -> None:
    with pytest.raises(ValueError, match="not found"):
        filter_from_model(Article, include={"nope"})


def test_order_from_model() -> None:
    article_order = order_from_model(Article, include={"title", "created_at"}, name="ArticleOrder")
    assert article_order.__name__ == "ArticleOrder"
    inst = article_order(title=Ordering.ASC, created_at=Ordering.DESC)
    assert inst.title == Ordering.ASC
    assert inst.created_at == Ordering.DESC


def test_order_from_model_empty_raises() -> None:
    with pytest.raises(ValueError, match="no orderable"):
        order_from_model(Article, include=set())


SchemaArticleFilter = filter_from_model(Article, include={"title", "id"}, name="SchemaArticleFilter")


@strawberry.type
class _CodegenQuery:
    @strawberry.field
    def ping(self, filters: SchemaArticleFilter | None = None) -> str:
        return "ok"


def test_generated_filter_builds_strawberry_schema() -> None:
    schema = strawberry.Schema(query=_CodegenQuery)
    result = schema.execute_sync("{ ping }")
    assert result.errors is None
    assert result.data == {"ping": "ok"}

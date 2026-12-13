from __future__ import annotations

import enum
import uuid
from datetime import date, datetime  # noqa: TC003

import pytest
import strawberry
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from strawberry_alchemy import (
    BooleanFilter,
    DateFilter,
    DateTimeFilter,
    DecimalFilter,
    FloatFilter,
    IDFilter,
    IntFilter,
    JSONFilter,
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
    score: Mapped[float] = mapped_column(Float, default=0.0)
    price: Mapped[object] = mapped_column(Numeric(10, 2), default=0)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    published_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[Status] = mapped_column(Enum(Status))
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    blob: Mapped[str | None] = mapped_column(String(16), nullable=True)
    notes: Mapped[list[ArticleNote]] = relationship("ArticleNote", back_populates="article")


class ArticleNote(_Base):
    __tablename__ = "article_note"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("article.id"))
    article: Mapped[Article] = relationship("Article", back_populates="notes")


def test_filter_from_model_maps_column_types() -> None:
    article_filter = filter_from_model(Article, exclude={"blob"}, include_relationships=True)
    annotations = article_filter.__annotations__
    assert annotations["title"] == StringFilter | None
    assert annotations["body"] == StringFilter | None
    assert annotations["views"] == IntFilter | None
    assert annotations["score"] == FloatFilter | None
    assert annotations["price"] == DecimalFilter | None
    assert annotations["meta"] == JSONFilter | None
    assert annotations["published"] == BooleanFilter | None
    assert annotations["published_on"] == DateFilter | None
    assert annotations["created_at"] == DateTimeFilter | None
    assert annotations["id"] == IDFilter | None
    assert "notes" in annotations
    assert "AND" in annotations
    assert "OR" in annotations
    assert "blob" not in annotations
    assert "status" in annotations  # EnumFilter[...]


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

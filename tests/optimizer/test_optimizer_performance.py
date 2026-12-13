from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, ClassVar, cast
from uuid import UUID, uuid4

import pytest
import strawberry
from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from strawberry.types import Info  # noqa: TC002

from strawberry_alchemy.analytics import CallbackConnector, clear_analytics, configure_analytics
from strawberry_alchemy.enums import Ordering  # noqa: TC001
from strawberry_alchemy.filtering.access_control import AccessControlFilter
from strawberry_alchemy.optimizer.query_analyzer import QueryAnalyzer
from strawberry_alchemy.optimizer.query_optimizer import QueryOptimizer
from strawberry_alchemy.types.base_node import BaseNodeType
from strawberry_alchemy.types.list_result import ListResult  # noqa: TC001
from strawberry_alchemy.types.node_config import NodeConfig

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Iterator


class _TestBase(DeclarativeBase):
    pass


class Author(_TestBase):
    __tablename__ = "perf_authors"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    posts: Mapped[list[Post]] = relationship(back_populates="author")


class Post(_TestBase):
    __tablename__ = "perf_posts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("perf_authors.id"))
    title: Mapped[str] = mapped_column(String(100))
    seq: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    author: Mapped[Author | None] = relationship(back_populates="posts")


class OpenAuthorAccessFilter(AccessControlFilter):
    model_class = Author

    @staticmethod
    async def apply_filter(query: Any, model: type[Any], context_user: Any) -> Any:
        return query


class OpenPostAccessFilter(AccessControlFilter):
    model_class = Post

    @staticmethod
    async def apply_filter(query: Any, model: type[Any], context_user: Any) -> Any:
        return query


@strawberry.type
class PostType(BaseNodeType):
    access_filter: ClassVar[type[AccessControlFilter]] = OpenPostAccessFilter
    node_config: ClassVar[NodeConfig] = NodeConfig(max_items=None)

    title: str | None = strawberry.UNSET
    seq: int | None = strawberry.UNSET
    author: AuthorType | None = strawberry.UNSET


@strawberry.type
class AuthorType(BaseNodeType):
    access_filter: ClassVar[type[AccessControlFilter]] = OpenAuthorAccessFilter
    node_config: ClassVar[NodeConfig] = NodeConfig(max_items=None)

    name: str | None = strawberry.UNSET
    posts: list[PostType] | None = strawberry.UNSET


@strawberry.input
class PostOrder:
    seq: Ordering | None = strawberry.UNSET


@strawberry.input
class AuthorOrder:
    posts: PostOrder | None = strawberry.UNSET


class GraphQLContext:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self.db_execution_lock = asyncio.Lock()

    async def get_session(self) -> AsyncSession:
        return self._session


@strawberry.type
class Query:
    @strawberry.field
    async def authors(
        self,
        info: Info,
        order: AuthorOrder | None = strawberry.UNSET,
    ) -> ListResult[AuthorType]:
        return await AuthorType.resolve_list(info, order=order)

    @strawberry.field
    async def posts(self, info: Info) -> ListResult[PostType]:
        return await PostType.resolve_list(info)


@pytest.fixture
async def session() -> AsyncGenerator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(_TestBase.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db:
        now = datetime.now(tz=UTC)
        db.add(
            Author(
                id=uuid4(),
                name="Ada",
                created_at=now,
                updated_at=now,
                posts=[
                    Post(
                        id=uuid4(),
                        title="first",
                        seq=1,
                        body="x" * 20,
                        created_at=now,
                        updated_at=now,
                    ),
                    Post(
                        id=uuid4(),
                        title="second",
                        seq=2,
                        body="y" * 20,
                        created_at=now,
                        updated_at=now,
                    ),
                ],
            )
        )
        await db.commit()
        yield db

    await engine.dispose()


@pytest.fixture
def reports() -> Iterator[list[Any]]:
    captured: list[Any] = []
    configure_analytics(connectors=[CallbackConnector(captured.append)], log_sql=True)
    yield captured
    clear_analytics()


def _query_labels(reports: list[Any]) -> list[str]:
    labels: list[str] = []
    for report in reports:
        labels.extend(q.label for q in report.queries)
    return labels


@pytest.mark.asyncio
async def test_resolve_list_skips_count_unless_total_count_selected(session: AsyncSession, reports: list[Any]) -> None:
    schema = strawberry.Schema(query=Query)
    context = GraphQLContext(session)

    without_total = await schema.execute(
        """
        query {
          authors { items { name } }
        }
        """,
        context_value=context,
    )
    assert without_total.errors is None, without_total.errors
    assert "count" not in _query_labels(reports)

    reports.clear()
    with_total = await schema.execute(
        """
        query {
          authors { items { name } totalCount }
        }
        """,
        context_value=context,
    )
    assert with_total.errors is None, with_total.errors
    assert with_total.data is not None
    assert with_total.data["authors"]["totalCount"] == 1
    assert "count" in _query_labels(reports)


@pytest.mark.asyncio
async def test_count_sql_selects_primary_key_not_full_entity(session: AsyncSession, reports: list[Any]) -> None:
    schema = strawberry.Schema(query=Query)
    context = GraphQLContext(session)
    result = await schema.execute(
        """
        query {
          posts { items { title } totalCount }
        }
        """,
        context_value=context,
    )
    assert result.errors is None, result.errors
    count_sql = next(q.sql for report in reports for q in report.queries if q.label == "count")
    lowered = count_sql.lower()
    assert "count(" in lowered
    assert "perf_posts.body" not in lowered
    assert "body" not in lowered


@pytest.mark.asyncio
async def test_to_one_uses_joinedload(session: AsyncSession, reports: list[Any]) -> None:
    schema = strawberry.Schema(query=Query)
    context = GraphQLContext(session)
    result = await schema.execute(
        """
        query {
          posts {
            items { title author { name } }
          }
        }
        """,
        context_value=context,
    )
    assert result.errors is None, result.errors
    assert result.data is not None
    assert {item["author"]["name"] for item in result.data["posts"]["items"]} == {"Ada"}
    strategies = [ls.strategy for report in reports for ls in report.load_strategies]
    assert any(s.startswith("joinedload") for s in strategies)
    assert not any(s.startswith("selectinload") for s in strategies)


@pytest.mark.asyncio
async def test_nested_order_does_not_mutate_relationship_property(
    session: AsyncSession,
) -> None:
    schema = strawberry.Schema(query=Query)
    context = GraphQLContext(session)
    original = Post.author.property.order_by
    posts_original = Author.posts.property.order_by

    result = await schema.execute(
        """
        query {
          authors(order: { posts: { seq: DESC } }) {
            items { name posts { title seq } }
          }
        }
        """,
        context_value=context,
    )
    assert result.errors is None, result.errors
    assert result.data is not None
    seqs = [p["seq"] for p in result.data["authors"]["items"][0]["posts"]]
    assert seqs == [2, 1]
    assert Post.author.property.order_by is original
    assert Author.posts.property.order_by is posts_original


def test_unique_only_when_annotations_or_filter_joins() -> None:
    assert QueryOptimizer._needs_unique(annotations=False, filter_joins=False) is False
    assert QueryOptimizer._needs_unique(annotations=True, filter_joins=False) is True
    assert QueryOptimizer._needs_unique(annotations=False, filter_joins=True) is True


def test_sql_for_analyzer_skips_compile_when_log_sql_disabled() -> None:
    class Boom:
        def compile(self, *args: Any, **kwargs: Any) -> str:
            raise AssertionError("should not compile SQL when log_sql is false")

    optimizer = QueryOptimizer(
        info=cast("Any", object()),
        session=cast("Any", object()),
        analyzer=QueryAnalyzer(log_sql=False),
    )
    assert optimizer._sql_for_analyzer(Boom()) == "<sql logging disabled>"

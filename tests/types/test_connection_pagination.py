from __future__ import annotations

import asyncio
import base64
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar
from uuid import UUID, uuid4

import pytest
import strawberry
from sqlalchemy import DateTime, String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from strawberry.schema.config import StrawberryConfig
from strawberry.types import Info  # noqa: TC002

from strawberry_alchemy.filtering.access_control import AccessControlFilter
from strawberry_alchemy.types.base_node import BaseNodeType
from strawberry_alchemy.types.connection import OptimizedListConnection  # noqa: TC001


class _TestBase(DeclarativeBase):
    pass


class ItemModel(_TestBase):
    __tablename__ = "conn_page_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column()
    title: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ItemAccessFilter(AccessControlFilter):
    model_class = ItemModel

    @staticmethod
    async def apply_filter(query: Any, model: type[Any], context_user: Any) -> Any:
        return query


@strawberry.type
class ItemType(BaseNodeType):
    access_filter: ClassVar[type[AccessControlFilter]] = ItemAccessFilter

    owner_id: UUID | None = strawberry.UNSET
    title: str | None = strawberry.UNSET


class GraphQLContext:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self.identity = None
        self.db_execution_lock = asyncio.Lock()

    async def get_session(self) -> AsyncSession:
        return self._session


@strawberry.type
class Query:
    @strawberry.field
    async def items(
        self,
        info: Info,
        first: int | None = None,
        after: str | None = None,
        last: int | None = None,
        before: str | None = None,
    ) -> OptimizedListConnection[ItemType]:
        return await ItemType.resolve_connection(
            info,
            first=first,
            after=after,
            last=last,
            before=before,
        )


def _cursor(index: int) -> str:
    return base64.b64encode(f"arrayconnection:{index}".encode()).decode()


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(_TestBase.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db:
        owner = uuid4()
        base = datetime(2024, 1, 1, tzinfo=UTC)
        # Default order is created_at DESC — insert so titles sort as i29..i00 for DESC.
        for i in range(30):
            db.add(
                ItemModel(
                    id=uuid4(),
                    owner_id=owner,
                    title=f"i{i:02d}",
                    created_at=base + timedelta(seconds=i),
                    updated_at=base + timedelta(seconds=i),
                )
            )
        await db.commit()
        yield db

    await engine.dispose()


@pytest.mark.asyncio
async def test_connection_defaults_to_relay_max_results_limit(session: AsyncSession) -> None:
    schema = strawberry.Schema(query=Query, config=StrawberryConfig(relay_max_results=10))
    context = GraphQLContext(session)

    result = await schema.execute(
        """
        query {
          items {
            edges { node { title } cursor }
            pageInfo { hasNextPage hasPreviousPage }
            totalCount
          }
        }
        """,
        context_value=context,
    )
    assert result.errors is None
    assert result.data is not None
    conn = result.data["items"]
    assert len(conn["edges"]) == 10
    assert conn["pageInfo"]["hasNextPage"] is True
    assert conn["totalCount"] == 30


@pytest.mark.asyncio
async def test_connection_last_before_window_and_cursors(session: AsyncSession) -> None:
    schema = strawberry.Schema(query=Query, config=StrawberryConfig(relay_max_results=100))
    context = GraphQLContext(session)

    # Default order created_at DESC → index 0 is newest (i29). before index 20, last 5 → 15..19.
    result = await schema.execute(
        """
        query ($before: String!) {
          items(before: $before, last: 5) {
            edges { node { title } cursor }
            pageInfo { hasNextPage hasPreviousPage }
          }
        }
        """,
        variable_values={"before": _cursor(20)},
        context_value=context,
    )
    assert result.errors is None
    assert result.data is not None
    edges = result.data["items"]["edges"]
    assert len(edges) == 5
    titles = [e["node"]["title"] for e in edges]
    # DESC: index 0 = i29, index 15 = i14, index 19 = i10
    assert titles == [f"i{n:02d}" for n in (14, 13, 12, 11, 10)]
    assert [e["cursor"] for e in edges] == [_cursor(i) for i in range(15, 20)]
    assert result.data["items"]["pageInfo"]["hasNextPage"] is True
    assert result.data["items"]["pageInfo"]["hasPreviousPage"] is True


@pytest.mark.asyncio
async def test_total_count_not_faked_when_unselected(session: AsyncSession) -> None:
    schema = strawberry.Schema(query=Query, config=StrawberryConfig(relay_max_results=5))
    context = GraphQLContext(session)

    result = await schema.execute(
        """
        query {
          items(first: 3) {
            edges { node { title } }
            pageInfo { hasNextPage }
          }
        }
        """,
        context_value=context,
    )
    assert result.errors is None
    assert result.data is not None
    assert "totalCount" not in result.data["items"]
    assert len(result.data["items"]["edges"]) == 3

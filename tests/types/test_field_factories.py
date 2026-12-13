from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any, ClassVar
from uuid import UUID, uuid4

import pytest
import strawberry
from sqlalchemy import DateTime, String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from strawberry_alchemy import (
    AccessControlFilter,
    BaseNodeType,
    Ordering,
    StringFilter,
    connection_field,
    filter_input,
    list_field,
    node_field,
    order_input,
)


class _TestBase(DeclarativeBase):
    pass


class CardModel(_TestBase):
    __tablename__ = "factory_cards"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column()
    title: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CardAccessFilter(AccessControlFilter):
    model_class = CardModel

    @staticmethod
    async def apply_filter(query: Any, model: type[Any], context_user: Any) -> Any:
        return query


@strawberry.type
class CardType(BaseNodeType):
    access_filter: ClassVar[type[AccessControlFilter]] = CardAccessFilter

    owner_id: UUID | None = strawberry.UNSET
    title: str | None = strawberry.UNSET


@filter_input
class CardFilter:
    title: StringFilter | None = strawberry.UNSET


CardOrder = order_input("title", "created_at", name="CardOrder")


class GraphQLContext:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self.identity = None
        self.db_execution_lock = asyncio.Lock()

    async def get_session(self) -> AsyncSession:
        return self._session


@strawberry.type
class CardQueries:
    node = node_field(CardType, description="single card")
    list = list_field(CardType, filters=CardFilter, order=CardOrder)
    list_filters = list_field(CardType, filters=CardFilter, name="listFilters")
    list_order = list_field(CardType, order=CardOrder, name="listOrder")
    list_plain = list_field(CardType, name="listPlain")
    connection = connection_field(CardType, filters=CardFilter, order=CardOrder)
    connection_filters = connection_field(CardType, filters=CardFilter, name="connectionFilters")
    connection_order = connection_field(CardType, order=CardOrder, name="connectionOrder")
    connection_plain = connection_field(CardType, name="connectionPlain")


@strawberry.type
class Query:
    @strawberry.field
    def cards(self) -> CardQueries:
        return CardQueries()


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(_TestBase.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db:
        now = datetime.now(tz=UTC)
        owner = uuid4()
        db.add_all(
            [
                CardModel(id=uuid4(), owner_id=owner, title="bravo", created_at=now, updated_at=now),
                CardModel(id=uuid4(), owner_id=owner, title="alpha", created_at=now, updated_at=now),
            ]
        )
        await db.commit()
        yield db

    await engine.dispose()


@pytest.mark.asyncio
async def test_field_factories_list_and_connection(session: AsyncSession) -> None:
    schema = strawberry.Schema(query=Query)
    context = GraphQLContext(session)

    listed = await schema.execute(
        """
        query {
          cards {
            list(order: { title: ASC }) {
              items { title }
              totalCount
            }
            connection(first: 10) {
              totalCount
              edges { node { title } }
            }
          }
        }
        """,
        context_value=context,
    )
    assert listed.errors is None
    assert listed.data is not None
    cards = listed.data["cards"]
    assert cards["list"]["totalCount"] == 2
    assert [i["title"] for i in cards["list"]["items"]] == ["alpha", "bravo"]
    assert cards["connection"]["totalCount"] == 2

    # Smoke: Ordering enum is the same object process_order expects
    assert Ordering.ASC.value == "ASC"

    branches = await schema.execute(
        """
        query {
          cards {
            listFilters(filters: { title: { exact: "alpha" } }) { totalCount }
            listOrder(order: { title: DESC }) { items { title } }
            listPlain { totalCount }
            connectionFilters(first: 1, filters: { title: { exact: "alpha" } }) {
              edges { node { title } }
            }
            connectionOrder(first: 1, order: { title: ASC }) {
              edges { node { title } }
            }
            connectionPlain(first: 1) { totalCount }
          }
        }
        """,
        context_value=context,
    )
    assert branches.errors is None
    assert branches.data is not None
    assert branches.data["cards"]["listFilters"]["totalCount"] == 1
    assert branches.data["cards"]["listPlain"]["totalCount"] == 2
    assert branches.data["cards"]["connectionPlain"]["totalCount"] == 2

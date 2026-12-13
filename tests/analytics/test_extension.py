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
    AlchemyAnalyticsExtension,
    BaseNodeType,
    CallbackConnector,
    ListResult,
    clear_analytics,
    list_field,
)


class _TestBase(DeclarativeBase):
    pass


class MetricModel(_TestBase):
    __tablename__ = "analytics_metric_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column()
    title: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MetricAccessFilter(AccessControlFilter):
    model_class = MetricModel

    @staticmethod
    async def apply_filter(query: Any, model: type[Any], context_user: Any) -> Any:
        return query


@strawberry.type
class MetricType(BaseNodeType):
    access_filter: ClassVar[type[AccessControlFilter]] = MetricAccessFilter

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
    items = list_field(MetricType)


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(_TestBase.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        now = datetime.now(tz=UTC)
        db.add(
            MetricModel(id=uuid4(), owner_id=uuid4(), title="one", created_at=now, updated_at=now),
        )
        await db.commit()
        yield db
    await engine.dispose()


@pytest.fixture(autouse=True)
def _clear_analytics() -> Any:
    clear_analytics()
    yield
    clear_analytics()


@pytest.mark.asyncio
async def test_analytics_extension_emits_and_includes_response(session: AsyncSession) -> None:
    seen: list[Any] = []
    schema = strawberry.Schema(
        query=Query,
        extensions=[
            lambda: AlchemyAnalyticsExtension(
                connectors=[CallbackConnector(seen.append)],
                include_in_response=True,
                log_sql=False,
            ),
        ],
    )
    result = await schema.execute(
        """
        query {
          items { items { title } totalCount }
        }
        """,
        context_value=GraphQLContext(session),
    )
    assert result.errors is None
    assert result.data is not None
    assert result.data["items"]["totalCount"] == 1
    assert len(seen) >= 1
    assert seen[0].model_name == "MetricModel"
    assert result.extensions is not None
    assert "alchemyAnalytics" in result.extensions
    payload = result.extensions["alchemyAnalytics"]
    assert payload["queryCount"] >= 1
    assert payload["reports"][0]["model"] == "MetricModel"


@pytest.mark.asyncio
async def test_analytics_extension_can_be_disabled(session: AsyncSession) -> None:
    seen: list[Any] = []
    schema = strawberry.Schema(
        query=Query,
        extensions=[
            lambda: AlchemyAnalyticsExtension(
                enabled=False,
                connectors=[CallbackConnector(seen.append)],
                include_in_response=True,
            ),
        ],
    )
    result = await schema.execute(
        "query { items { items { title } } }",
        context_value=GraphQLContext(session),
    )
    assert result.errors is None
    assert seen == []
    assert not result.extensions or "alchemyAnalytics" not in (result.extensions or {})


def test_list_field_return_type_smoke() -> None:
    # Keep import of ListResult used by factories honest for type checkers.
    assert ListResult is not None

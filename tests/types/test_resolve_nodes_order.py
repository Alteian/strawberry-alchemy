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
from strawberry.types import Info  # noqa: TC002

from strawberry_alchemy.filtering.access_control import AccessControlFilter
from strawberry_alchemy.types.base_node import BaseNodeType


class _TestBase(DeclarativeBase):
    pass


class DocModel(_TestBase):
    __tablename__ = "resolve_nodes_docs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column()
    title: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


OWNER_A = uuid4()
OWNER_B = uuid4()
DOC_A1 = uuid4()
DOC_A2 = uuid4()
DOC_B1 = uuid4()


class DocAccessFilter(AccessControlFilter):
    model_class = DocModel

    @staticmethod
    async def apply_filter(query: Any, model: type[Any], context_user: Any) -> Any:
        if context_user is None:
            return query.where(False)
        return query.where(model.owner_id == context_user.id)


@strawberry.type
class DocType(BaseNodeType):
    access_filter: ClassVar[type[AccessControlFilter]] = DocAccessFilter

    owner_id: UUID | None = strawberry.UNSET
    title: str | None = strawberry.UNSET


class _User:
    def __init__(self, user_id: UUID) -> None:
        self.id = user_id


class GraphQLContext:
    def __init__(self, session: AsyncSession, identity: Any = None) -> None:
        self._session = session
        self.identity = identity
        self.db_execution_lock = asyncio.Lock()

    async def get_session(self) -> AsyncSession:
        return self._session


@strawberry.type
class Query:
    @strawberry.field
    async def docs(self, info: Info, ids: list[strawberry.ID]) -> list[DocType | None]:
        return await DocType.resolve_nodes(info, node_ids=[str(i) for i in ids])


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(_TestBase.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db:
        now = datetime.now(tz=UTC)
        db.add_all(
            [
                DocModel(id=DOC_A1, owner_id=OWNER_A, title="a1", created_at=now, updated_at=now),
                DocModel(id=DOC_A2, owner_id=OWNER_A, title="a2", created_at=now, updated_at=now),
                DocModel(id=DOC_B1, owner_id=OWNER_B, title="b1", created_at=now, updated_at=now),
            ]
        )
        await db.commit()
        yield db

    await engine.dispose()


@pytest.mark.asyncio
async def test_resolve_nodes_preserves_order_and_pads_none(session: AsyncSession) -> None:
    schema = strawberry.Schema(query=Query)
    context = GraphQLContext(session, identity=_User(OWNER_A))
    missing = uuid4()

    result = await schema.execute(
        """
        query ($ids: [ID!]!) {
          docs(ids: $ids) { title }
        }
        """,
        variable_values={"ids": [str(DOC_A2), str(missing), str(DOC_A1), str(DOC_B1)]},
        context_value=context,
    )
    assert result.errors is None
    assert result.data is not None
    docs = result.data["docs"]
    assert len(docs) == 4
    assert docs[0]["title"] == "a2"
    assert docs[1] is None
    assert docs[2]["title"] == "a1"
    # ACL-hidden owner B → None (not omitted)
    assert docs[3] is None

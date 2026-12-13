from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from strawberry_alchemy import (
    prepare_command,
    resolve_actor,
    transactional,
)
from strawberry_alchemy.decorators import with_db_lock


class _Base(DeclarativeBase):
    pass


class DummyCommand(BaseModel):
    title: str
    actor_user_id: str | None = None
    tenant_id: str | None = None


class _User:
    def __init__(self) -> None:
        self.id = str(uuid4())


class _Context:
    def __init__(self, session: AsyncSession, user: _User | None = None) -> None:
        self._session = session
        self.user = user
        self.tenant_id = "tenant-1"
        self.db_execution_lock = asyncio.Lock()

    async def get_session(self) -> AsyncSession:
        return self._session

    @property
    def identity(self):  # noqa: ANN201
        async def _id() -> _User | None:
            return self.user

        return _id()


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(_Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        yield db
    await engine.dispose()


@pytest.mark.asyncio
async def test_transactional_commits(session: AsyncSession) -> None:
    calls: list[str] = []

    @transactional()
    async def work(*, session: AsyncSession) -> str:
        calls.append("ran")
        return "ok"

    assert await work(session=session) == "ok"
    assert calls == ["ran"]


@pytest.mark.asyncio
async def test_with_db_lock(session: AsyncSession) -> None:
    ctx = _Context(session)
    info = SimpleNamespace(context=ctx)
    held: list[bool] = []

    @with_db_lock
    async def work(*, info: object) -> str:
        held.append(ctx.db_execution_lock.locked())
        return "done"

    assert await work(info=info) == "done"
    assert held == [True]


@pytest.mark.asyncio
async def test_prepare_command_injects_actor(session: AsyncSession) -> None:
    user = _User()
    ctx = _Context(session, user=user)
    info = SimpleNamespace(context=ctx)

    class _Input:
        __strawberry_definition__ = SimpleNamespace(
            fields=[SimpleNamespace(python_name="title")],
        )
        title = "Hello"

    actor = await resolve_actor(info)  # type: ignore[arg-type]
    assert actor is not None and actor.id == user.id

    cmd, meta = await prepare_command(info, DummyCommand, _Input())  # type: ignore[arg-type]
    assert cmd.title == "Hello"
    assert cmd.actor_user_id == user.id
    assert cmd.tenant_id == "tenant-1"
    assert meta.actor_id == user.id
    assert meta.tenant_id == "tenant-1"

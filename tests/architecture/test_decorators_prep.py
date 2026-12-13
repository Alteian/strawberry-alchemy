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
    prepare_mutation,
    resolve_actor,
    transactional,
)
from strawberry_alchemy.decorators import after_write_resolve, with_db_lock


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


@pytest.mark.asyncio
async def test_transactional_from_info_and_nested(session: AsyncSession) -> None:
    ctx = _Context(session)
    info = SimpleNamespace(context=ctx)

    @transactional()
    async def outer(*, session: AsyncSession, info: object | None = None) -> str:
        @transactional(nested=True, commit=False)
        async def inner(*, session: AsyncSession) -> str:
            return "inner"

        assert await inner(session=session) == "inner"
        return "outer"

    assert await outer(info=info) == "outer"


@pytest.mark.asyncio
async def test_transactional_requires_session() -> None:
    @transactional()
    async def work(*, session: AsyncSession | None = None) -> str:
        return "x"

    with pytest.raises(TypeError, match="requires session"):
        await work()


@pytest.mark.asyncio
async def test_with_db_lock_requires_info() -> None:
    @with_db_lock
    async def work() -> str:
        return "x"

    with pytest.raises(TypeError, match="requires an Info"):
        await work()


@pytest.mark.asyncio
async def test_with_db_lock_as_call_form(session: AsyncSession) -> None:
    ctx = _Context(session)
    info = SimpleNamespace(context=ctx)

    @with_db_lock()
    async def work(*, info: object) -> str:
        return "y"

    assert await work(info=info) == "y"


@pytest.mark.asyncio
async def test_after_write_resolve_success_and_lookup(session: AsyncSession) -> None:
    ctx = _Context(session)
    info = SimpleNamespace(context=ctx)
    node_id = uuid4()

    class _Node:
        pass

    async def fake_resolve(info_arg: object, node_type: type, nid: object, field: str | None = None) -> object | None:
        if nid == node_id:
            return _Node()
        return None

    import strawberry_alchemy.decorators as decorators_mod

    original = decorators_mod.resolve_mutation_node
    decorators_mod.resolve_mutation_node = fake_resolve  # type: ignore[assignment]
    try:

        @after_write_resolve(_Node)
        async def create(*, info: object) -> SimpleNamespace:
            return SimpleNamespace(id=node_id)

        assert isinstance(await create(info=info), _Node)

        @after_write_resolve(_Node)
        async def create_missing(*, info: object) -> SimpleNamespace:
            return SimpleNamespace(id=uuid4())

        with pytest.raises(LookupError, match="Failed to resolve"):
            await create_missing(info=info)

        @after_write_resolve(_Node)
        async def create_no_info() -> SimpleNamespace:
            return SimpleNamespace(id=node_id)

        with pytest.raises(TypeError, match="requires Info"):
            await create_no_info()
    finally:
        decorators_mod.resolve_mutation_node = original


@pytest.mark.asyncio
async def test_prepare_mutation_with_command_and_errors(session: AsyncSession) -> None:
    user = _User()
    ctx = _Context(session, user=user)
    info = SimpleNamespace(context=ctx)

    class _Input:
        __strawberry_definition__ = SimpleNamespace(
            fields=[SimpleNamespace(python_name="title")],
        )
        title = "Hello"

    prepared = await prepare_mutation(
        info,  # type: ignore[arg-type]
        command_cls=DummyCommand,
        command_input=_Input(),
    )
    assert prepared.command is not None
    assert prepared.command.title == "Hello"
    assert prepared.adapter.tenant_id == "tenant-1"

    with pytest.raises(TypeError, match="command_input"):
        await prepare_mutation(info, command_cls=DummyCommand)  # type: ignore[arg-type]

    # sync user on context (no awaitable identity)
    ctx2 = SimpleNamespace(
        get_session=ctx.get_session,
        user=user,
        identity=None,
        tenant_id="t2",
        db_execution_lock=asyncio.Lock(),
    )
    info2 = SimpleNamespace(context=ctx2)
    actor = await resolve_actor(info2)  # type: ignore[arg-type]
    assert actor is user

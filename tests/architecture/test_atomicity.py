from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Integer, String, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from strawberry_alchemy import AggregateRoot, DomainEvent
from strawberry_alchemy.architecture.atomicity import (
    AtomicUnitOfWork,
    CallbackOutbox,
    atomic,
    run_atomic,
)


class _Base(DeclarativeBase):
    pass


class Item(_Base):
    __tablename__ = "item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64))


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
async def test_atomic_commits_and_rollbacks(session: AsyncSession) -> None:
    async with atomic(session):
        session.add(Item(name="a"))

    rows = (await session.execute(select(Item))).scalars().all()
    assert len(rows) == 1

    with pytest.raises(RuntimeError, match="boom"):
        async with atomic(session):
            session.add(Item(name="b"))
            raise RuntimeError("boom")

    rows = (await session.execute(select(Item))).scalars().all()
    assert [r.name for r in rows] == ["a"]


@pytest.mark.asyncio
async def test_run_atomic_sequential(session: AsyncSession) -> None:
    async def add_one(db: AsyncSession) -> str:
        db.add(Item(name="x"))
        return "x"

    async def add_two(db: AsyncSession) -> str:
        db.add(Item(name="y"))
        return "y"

    results = await run_atomic(session, add_one, add_two)
    assert results == ["x", "y"]
    rows = (await session.execute(select(Item))).scalars().all()
    assert {r.name for r in rows} == {"x", "y"}


@pytest.mark.asyncio
async def test_atomic_unit_of_work_outbox_on_commit(session: AsyncSession) -> None:
    seen: list[DomainEvent] = []

    async def sink(db: AsyncSession, events: Any) -> None:
        seen.extend(events)
        db.add(Item(name="outbox-marker"))

    aggregate = AggregateRoot(id=uuid4())
    aggregate.record(DomainEvent("ItemCreated", aggregate_id=aggregate.id))

    async with AtomicUnitOfWork(session, outbox=CallbackOutbox(sink)) as uow:
        session.add(Item(name="entity"))
        uow.collect_from(aggregate)
        assert len(uow.pending_events) == 1
        await uow.commit()

    assert len(seen) == 1
    assert seen[0].event_name == "ItemCreated"
    names = {r.name for r in (await session.execute(select(Item))).scalars().all()}
    assert names == {"entity", "outbox-marker"}


@pytest.mark.asyncio
async def test_atomic_unit_of_work_skips_outbox_on_rollback(session: AsyncSession) -> None:
    calls = {"n": 0}

    async def sink(db: AsyncSession, events: Any) -> None:
        calls["n"] += 1

    with pytest.raises(RuntimeError):
        async with AtomicUnitOfWork(session, outbox=CallbackOutbox(sink)) as uow:
            uow.collect(DomainEvent("Nope"))
            session.add(Item(name="z"))
            raise RuntimeError("fail")

    assert calls["n"] == 0
    rows = (await session.execute(select(Item))).scalars().all()
    assert rows == []


@pytest.mark.asyncio
async def test_atomic_nested_savepoint(session: AsyncSession) -> None:
    async with atomic(session):
        session.add(Item(name="outer"))
        with pytest.raises(RuntimeError):
            async with atomic(session, nested=True):
                session.add(Item(name="inner"))
                raise RuntimeError("inner-fail")
        session.add(Item(name="after"))

    names = {r.name for r in (await session.execute(select(Item))).scalars().all()}
    assert names == {"outer", "after"}

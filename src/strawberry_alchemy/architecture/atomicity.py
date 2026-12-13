"""Same-transaction atomicity helpers and thin outbox support."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from strawberry_alchemy.architecture.hexagonal import UnitOfWork

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from strawberry_alchemy.architecture.ddd import AggregateRoot, DomainEvent

__all__ = (
    "AtomicUnitOfWork",
    "CallbackOutbox",
    "OutboxSink",
    "atomic",
    "run_atomic",
)


@runtime_checkable
class OutboxSink(Protocol):
    """Persist domain events in the same transaction as the write."""

    async def append(self, session: AsyncSession, events: Sequence[DomainEvent]) -> None: ...


@dataclass(slots=True)
class CallbackOutbox:
    """Adapt a user callable into an ``OutboxSink`` (no mandated table schema)."""

    sink: Callable[[AsyncSession, Sequence[DomainEvent]], Awaitable[None]]

    async def append(self, session: AsyncSession, events: Sequence[DomainEvent]) -> None:
        await self.sink(session, events)


@dataclass
class AtomicUnitOfWork(UnitOfWork):
    """Unit of work that can collect domain events and flush an outbox before commit.

    Example::

        async with AtomicUnitOfWork(session, outbox=CallbackOutbox(write_rows)) as uow:
            await repo.create(schema, should_commit=False)
            uow.collect_from(aggregate)
            await uow.commit()
    """

    outbox: OutboxSink | None = None
    _events: list[DomainEvent] = field(default_factory=list, init=False, repr=False)

    def collect(self, *events: DomainEvent) -> None:
        self._events.extend(events)

    def collect_from(self, aggregate: AggregateRoot) -> None:
        self._events.extend(aggregate.pull_events())

    @property
    def pending_events(self) -> tuple[DomainEvent, ...]:
        return tuple(self._events)

    async def commit(self) -> None:
        if self.outbox is not None and self._events:
            await self.outbox.append(self.session, tuple(self._events))
        await super().commit()
        self._events.clear()


@asynccontextmanager
async def atomic(session: AsyncSession, *, nested: bool = False) -> AsyncIterator[AsyncSession]:
    """Run a block in a transaction (or nested SAVEPOINT); rollback on error.

    Prefer ``AtomicUnitOfWork`` when you also need outbox / event collection.
    For decorator style, use ``@transactional``.
    """
    if nested:
        async with session.begin_nested():
            yield session
        return

    # If already in a transaction, use a SAVEPOINT so outer callers still own commit.
    if session.in_transaction():
        async with session.begin_nested():
            yield session
        return

    async with session.begin():
        yield session


async def run_atomic(
    session: AsyncSession,
    *ops: Callable[[AsyncSession], Awaitable[Any]],
    nested: bool = False,
) -> list[Any]:
    """Run callables sequentially against ``session`` inside one atomic block."""
    results: list[Any] = []
    async with atomic(session, nested=nested):
        for op in ops:
            results.append(await op(session))
    return results

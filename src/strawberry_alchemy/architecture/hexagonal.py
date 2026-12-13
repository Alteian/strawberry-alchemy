"""Hexagonal (ports & adapters) helpers around SQLAlchemy sessions."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from sqlalchemy.ext.asyncio import AsyncSession


@runtime_checkable
class Port(Protocol):
    """Marker for inbound/outbound ports (application-facing interfaces)."""


@runtime_checkable
class OutboundPort(Port, Protocol):
    """Driven port — persistence, messaging, external APIs."""


@runtime_checkable
class InboundPort(Port, Protocol):
    """Driving port — use-cases invoked from GraphQL / HTTP / workers."""


@dataclass
class UnitOfWork:
    """Thin unit-of-work over an ``AsyncSession``.

    Hexagonal adapters keep the session here; application services depend on
    this port rather than SQLAlchemy directly::

        async with UnitOfWork(session) as uow:
            await repo.create(..., should_commit=False)
            await uow.commit()
    """

    session: AsyncSession
    _committed: bool = field(default=False, init=False, repr=False)

    async def commit(self) -> None:
        await self.session.commit()
        self._committed = True

    async def rollback(self) -> None:
        await self.session.rollback()
        self._committed = False

    async def flush(self) -> None:
        await self.session.flush()

    async def __aenter__(self) -> UnitOfWork:
        return self

    async def __aexit__(self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: Any) -> None:
        if exc_type is not None:
            await self.rollback()
            return
        if not self._committed:
            await self.commit()


@asynccontextmanager
async def unit_of_work(session: AsyncSession) -> AsyncIterator[UnitOfWork]:
    """Async context manager alias for ``UnitOfWork``."""
    async with UnitOfWork(session) as uow:
        yield uow


async def _resolve_identity(context: Any) -> Any:
    identity = getattr(context, "identity", None)
    if identity is None:
        return getattr(context, "user", None)
    if hasattr(identity, "__await__"):
        return await identity
    return identity


@dataclass(frozen=True, slots=True)
class AdapterContext:
    """Bundle typically injected into Hexagonal adapters from GraphQL context."""

    session: AsyncSession
    identity: Any | None = None
    tenant_id: Any | None = None
    extras: dict[str, Any] = field(default_factory=dict)

    @classmethod
    async def from_info(cls, info: Any, *, tenant_attr: str = "tenant_id") -> AdapterContext:
        context = info.context
        session = await context.get_session()
        identity = await _resolve_identity(context)
        tenant_id = getattr(context, tenant_attr, None)
        return cls(session=session, identity=identity, tenant_id=tenant_id)


def provide[T](factory: Callable[..., T]) -> Callable[..., T]:
    """Identity decorator marking a Hexagonal provider/factory (documentation + tooling)."""
    factory.__alchemy_provider__ = True  # type: ignore[attr-defined]
    return factory

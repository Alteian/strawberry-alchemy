"""Typed context contract for BaseNodeType resolvers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    import asyncio

    from sqlalchemy.ext.asyncio import AsyncSession


@runtime_checkable
class AlchemyContext(Protocol):
    """Minimal ``info.context`` contract used by ``BaseNodeType.resolve_*``.

    Also provide ``identity`` (preferred) and/or ``user`` for ACL and permissions.
    Either may be a value or an awaitable; the optimizer resolves both.
    """

    db_execution_lock: asyncio.Lock

    async def get_session(self) -> AsyncSession: ...

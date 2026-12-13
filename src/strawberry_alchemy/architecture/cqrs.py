"""In-process CQRS helpers: commands, queries, handlers, and a simple bus."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar, cast, runtime_checkable

from strawberry_alchemy.architecture.results import Err, Ok, Result

C = TypeVar("C")
R = TypeVar("R")
Handler = Callable[[Any], Awaitable[Any]]


@runtime_checkable
class Command(Protocol):
    """Marker protocol for write-side messages."""


@runtime_checkable
class Query(Protocol):
    """Marker protocol for read-side messages."""


@dataclass(frozen=True, slots=True)
class CommandMeta:
    """Optional metadata attached when preparing commands from GraphQL."""

    actor_id: Any | None = None
    tenant_id: Any | None = None
    correlation_id: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)


def command_handler[C, R](
    command_type: type[C],
) -> Callable[[Callable[[C], Awaitable[R]]], Callable[[C], Awaitable[R]]]:
    """Decorator that registers an async command handler on the default bus."""

    def decorator(fn: Callable[[C], Awaitable[R]]) -> Callable[[C], Awaitable[R]]:
        get_command_bus().register_command(command_type, cast("Handler", fn))
        return fn

    return decorator


def query_handler[Q, R](
    query_type: type[Q],
) -> Callable[[Callable[[Q], Awaitable[R]]], Callable[[Q], Awaitable[R]]]:
    """Decorator that registers an async query handler on the default bus."""

    def decorator(fn: Callable[[Q], Awaitable[R]]) -> Callable[[Q], Awaitable[R]]:
        get_command_bus().register_query(query_type, cast("Handler", fn))
        return fn

    return decorator


class MessageBus:
    """Minimal in-process command/query bus for Hexagonal application services."""

    def __init__(self) -> None:
        self._commands: dict[type[Any], Handler] = {}
        self._queries: dict[type[Any], Handler] = {}

    def register_command(self, command_type: type[Any], handler: Handler) -> None:
        self._commands[command_type] = handler

    def register_query(self, query_type: type[Any], handler: Handler) -> None:
        self._queries[query_type] = handler

    def command_handlers(self) -> Mapping[type[Any], Handler]:
        return dict(self._commands)

    def query_handlers(self) -> Mapping[type[Any], Handler]:
        return dict(self._queries)

    async def execute[C, R](self, command: C) -> R:
        handler = self._commands.get(type(command))
        if handler is None:
            raise KeyError(f"No command handler registered for {type(command).__name__}")
        return cast("R", await handler(command))

    async def ask[Q, R](self, query: Q) -> R:
        handler = self._queries.get(type(query))
        if handler is None:
            raise KeyError(f"No query handler registered for {type(query).__name__}")
        return cast("R", await handler(query))

    async def execute_result[C, R](self, command: C) -> Result[R, Exception]:
        try:
            return Ok(await self.execute(command))
        except Exception as exc:
            return Err(exc)

    def clear(self) -> None:
        self._commands.clear()
        self._queries.clear()


_DEFAULT_BUS = MessageBus()


def get_command_bus() -> MessageBus:
    """Process-default bus (also handles queries). Prefer injecting in tests."""
    return _DEFAULT_BUS


def reset_command_bus() -> None:
    """Clear the default bus — for tests / worker recycle."""
    _DEFAULT_BUS.clear()

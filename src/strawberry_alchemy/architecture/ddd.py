"""Lightweight DDD building blocks (markers + event collection)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable
from uuid import UUID, uuid4

if TYPE_CHECKING:
    from collections.abc import Sequence


@runtime_checkable
class Identifiable(Protocol):
    id: UUID | str | int


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """Immutable domain event. Subclass or wrap with your payload fields."""

    event_name: str
    aggregate_id: UUID | str | None = None
    occurred_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    event_id: UUID = field(default_factory=uuid4)
    payload: dict[str, Any] = field(default_factory=dict)


class AggregateRoot:
    """Base for aggregate roots that collect domain events.

    Not tied to SQLAlchemy — use alongside your models or Pydantic schemas::

        class PostAggregate(AggregateRoot):
            def publish(self) -> None:
                self.record(DomainEvent("PostPublished", aggregate_id=self.id))
    """

    def __init__(self, id: UUID | str | None = None) -> None:  # noqa: A002
        self.id = id
        self._events: list[DomainEvent] = []

    def record(self, event: DomainEvent) -> None:
        self._events.append(event)

    def pull_events(self) -> list[DomainEvent]:
        events = list(self._events)
        self._events.clear()
        return events

    @property
    def pending_events(self) -> Sequence[DomainEvent]:
        return tuple(self._events)


@runtime_checkable
class ValueObject(Protocol):
    """Marker protocol for immutable value objects (prefer frozen dataclasses)."""

"""Helpers that reduce boilerplate for filter and order GraphQL inputs."""

from __future__ import annotations

from typing import Any

import strawberry

from strawberry_alchemy.enums import Ordering

__all__ = ("filter_input", "order_input")


def filter_input[T](cls: type[T]) -> type[T]:
    """Decorate a filter input class and inject recursive ``AND`` / ``OR`` fields.

    Use instead of repeating nesting on every filter::

        @filter_input
        class PostFilter:
            title: StringFilter | None = strawberry.UNSET
    """
    annotations = dict(getattr(cls, "__annotations__", {}))
    annotations.setdefault("AND", list[cls] | None)  # type: ignore[valid-type]
    annotations.setdefault("OR", list[cls] | None)  # type: ignore[valid-type]
    cls.__annotations__ = annotations
    target: Any = cls
    if not hasattr(cls, "AND"):
        target.AND = strawberry.UNSET
    if not hasattr(cls, "OR"):
        target.OR = strawberry.UNSET
    return strawberry.input(cls)


def order_input(*fields: str, name: str | None = None) -> type[Any]:
    """Build a Strawberry order input with ``Ordering`` fields.

    Matches what ``QueryOptimizer.process_order`` expects::

        PostOrder = order_input("title", "created_at", "updated_at")
    """
    if not fields:
        raise ValueError("order_input() requires at least one field name")

    class_name = name or "OrderInput"
    namespace: dict[str, Any] = {
        "__annotations__": {field: Ordering | None for field in fields},
        "__module__": "strawberry_alchemy.filtering.scaffolding",
    }
    for field in fields:
        namespace[field] = strawberry.UNSET
    cls = type(class_name, (), namespace)
    return strawberry.input(cls)

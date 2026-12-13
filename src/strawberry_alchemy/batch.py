"""Batch mutation helpers on top of repositories + ``mutation_nodes``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from strawberry_alchemy.types.mutation_resolve import resolve_mutation_nodes

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence
    from uuid import UUID

    from strawberry.types import Info

    from strawberry_alchemy.types.base_node import BaseNodeType

__all__ = ("BatchWriteResult", "batch_create", "batch_update", "resolve_written_nodes")


@dataclass(frozen=True, slots=True)
class BatchWriteResult[T]:
    """Payloads written plus optional GraphQL nodes resolved afterward."""

    written: list[T]
    nodes: list[Any] | None = None


async def resolve_written_nodes[TNode: BaseNodeType](
    info: Info,
    node_type: type[TNode],
    ids: Sequence[str | UUID],
    *,
    field: str | None = None,
) -> list[TNode | None]:
    """Resolve many optimizer-backed nodes after a batch write."""
    return await resolve_mutation_nodes(info, node_type, list(ids), field=field)


async def batch_create[TSchema](
    create_one: Callable[[TSchema], Awaitable[TSchema]],
    schemas: Sequence[TSchema],
    *,
    id_attr: str = "id",
    info: Info | None = None,
    node_type: type[BaseNodeType] | None = None,
    field: str | None = None,
) -> BatchWriteResult[TSchema]:
    """Create many rows via ``create_one``; optionally resolve GraphQL nodes.

    ``create_one`` should typically use ``should_commit=False`` inside an outer
    ``@transactional`` / ``atomic`` block.
    """
    written: list[TSchema] = []
    for schema in schemas:
        written.append(await create_one(schema))

    nodes: list[Any] | None = None
    if info is not None and node_type is not None:
        ids = [getattr(item, id_attr) for item in written]
        nodes = await resolve_written_nodes(info, node_type, ids, field=field)
    return BatchWriteResult(written=written, nodes=nodes)


async def batch_update[TSchema](
    update_one: Callable[[TSchema], Awaitable[TSchema]],
    schemas: Sequence[TSchema],
    *,
    id_attr: str = "id",
    info: Info | None = None,
    node_type: type[BaseNodeType] | None = None,
    field: str | None = None,
) -> BatchWriteResult[TSchema]:
    """Update many rows via ``update_one``; optionally resolve GraphQL nodes."""
    written: list[TSchema] = []
    for schema in schemas:
        written.append(await update_one(schema))

    nodes: list[Any] | None = None
    if info is not None and node_type is not None:
        ids = [getattr(item, id_attr) for item in written]
        nodes = await resolve_written_nodes(info, node_type, ids, field=field)
    return BatchWriteResult(written=written, nodes=nodes)

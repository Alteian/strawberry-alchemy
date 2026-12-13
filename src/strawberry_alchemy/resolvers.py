"""Field factories that wire BaseNodeType resolve helpers into Strawberry fields."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import strawberry
from strawberry.relay import GlobalID
from strawberry.types import Info

from strawberry_alchemy.types.connection import OptimizedListConnection
from strawberry_alchemy.types.list_result import ListResult
from strawberry_alchemy.types.mutation_resolve import resolve_mutation_node, resolve_mutation_nodes

if TYPE_CHECKING:
    from uuid import UUID

    from strawberry_alchemy.filtering.access_control import AccessControlFilter
    from strawberry_alchemy.types.base_node import BaseNodeType

__all__ = (
    "connection_field",
    "list_field",
    "mutation_node",
    "mutation_nodes",
    "node_field",
)


def _field_kwargs(
    *,
    name: str | None,
    description: str | None,
    deprecation_reason: str | None,
    permission_classes: list[Any] | None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if name is not None:
        kwargs["name"] = name
    if description is not None:
        kwargs["description"] = description
    if deprecation_reason is not None:
        kwargs["deprecation_reason"] = deprecation_reason
    if permission_classes is not None:
        kwargs["permission_classes"] = permission_classes
    return kwargs


def _annotate(fn: Any, annotations: dict[str, Any]) -> Any:
    """Overwrite GraphQL-facing annotations (signature uses Any for mypy)."""
    fn.__annotations__ = annotations
    return fn


def node_field(
    node_type: type[BaseNodeType],
    *,
    name: str | None = None,
    description: str | None = None,
    deprecation_reason: str | None = None,
    permission_classes: list[Any] | None = None,
) -> Any:
    """Relay ``node(id: GlobalID)`` field that delegates to ``resolve_node``."""

    async def resolve(root: Any, info: Any, id: Any) -> Any:  # noqa: A002
        return await node_type.resolve_node(node_id=id.node_id, info=info)

    _annotate(resolve, {"info": Info, "id": GlobalID, "return": node_type | None})
    return strawberry.field(
        resolver=resolve,
        **_field_kwargs(
            name=name,
            description=description,
            deprecation_reason=deprecation_reason,
            permission_classes=permission_classes,
        ),
    )


def list_field(
    node_type: type[BaseNodeType],
    *,
    filters: type[Any] | None = None,
    order: type[Any] | None = None,
    name: str | None = None,
    description: str | None = None,
    deprecation_reason: str | None = None,
    permission_classes: list[Any] | None = None,
) -> Any:
    """Offset/limit list field that delegates to ``resolve_list``."""
    field_opts = _field_kwargs(
        name=name,
        description=description,
        deprecation_reason=deprecation_reason,
        permission_classes=permission_classes,
    )
    return_annotation = ListResult[node_type]  # type: ignore[valid-type]
    filter_type = filters
    order_type = order

    if filter_type is not None and order_type is not None:

        async def resolve_both(
            root: Any,
            info: Any,
            limit: Any = None,
            offset: Any = None,
            filters: Any = strawberry.UNSET,
            order: Any = strawberry.UNSET,
        ) -> Any:
            kwargs: dict[str, Any] = {"limit": limit, "offset": offset}
            if filters is not strawberry.UNSET:
                kwargs["filters"] = filters
            if order is not strawberry.UNSET:
                kwargs["order"] = order
            return await node_type.resolve_list(info, **kwargs)

        _annotate(
            resolve_both,
            {
                "info": Info,
                "limit": int | None,
                "offset": int | None,
                "filters": filter_type | None,
                "order": order_type | None,
                "return": return_annotation,
            },
        )
        return strawberry.field(resolver=resolve_both, **field_opts)

    if filter_type is not None:

        async def resolve_filters(
            root: Any,
            info: Any,
            limit: Any = None,
            offset: Any = None,
            filters: Any = strawberry.UNSET,
        ) -> Any:
            kwargs: dict[str, Any] = {"limit": limit, "offset": offset}
            if filters is not strawberry.UNSET:
                kwargs["filters"] = filters
            return await node_type.resolve_list(info, **kwargs)

        _annotate(
            resolve_filters,
            {
                "info": Info,
                "limit": int | None,
                "offset": int | None,
                "filters": filter_type | None,
                "return": return_annotation,
            },
        )
        return strawberry.field(resolver=resolve_filters, **field_opts)

    if order_type is not None:

        async def resolve_order(
            root: Any,
            info: Any,
            limit: Any = None,
            offset: Any = None,
            order: Any = strawberry.UNSET,
        ) -> Any:
            kwargs: dict[str, Any] = {"limit": limit, "offset": offset}
            if order is not strawberry.UNSET:
                kwargs["order"] = order
            return await node_type.resolve_list(info, **kwargs)

        _annotate(
            resolve_order,
            {
                "info": Info,
                "limit": int | None,
                "offset": int | None,
                "order": order_type | None,
                "return": return_annotation,
            },
        )
        return strawberry.field(resolver=resolve_order, **field_opts)

    async def resolve_plain(root: Any, info: Any, limit: Any = None, offset: Any = None) -> Any:
        return await node_type.resolve_list(info, limit=limit, offset=offset)

    _annotate(
        resolve_plain,
        {
            "info": Info,
            "limit": int | None,
            "offset": int | None,
            "return": return_annotation,
        },
    )
    return strawberry.field(resolver=resolve_plain, **field_opts)


def connection_field(
    node_type: type[BaseNodeType],
    *,
    filters: type[Any] | None = None,
    order: type[Any] | None = None,
    name: str | None = None,
    description: str | None = None,
    deprecation_reason: str | None = None,
    permission_classes: list[Any] | None = None,
) -> Any:
    """Relay connection field that delegates to ``resolve_connection``."""
    field_opts = _field_kwargs(
        name=name,
        description=description,
        deprecation_reason=deprecation_reason,
        permission_classes=permission_classes,
    )
    return_annotation = OptimizedListConnection[node_type]  # type: ignore[valid-type]
    filter_type = filters
    order_type = order

    if filter_type is not None and order_type is not None:

        async def resolve_both(
            root: Any,
            info: Any,
            after: Any = None,
            before: Any = None,
            first: Any = None,
            last: Any = None,
            filters: Any = strawberry.UNSET,
            order: Any = strawberry.UNSET,
        ) -> Any:
            kwargs: dict[str, Any] = {
                "after": after,
                "before": before,
                "first": first,
                "last": last,
            }
            if filters is not strawberry.UNSET:
                kwargs["filters"] = filters
            if order is not strawberry.UNSET:
                kwargs["order"] = order
            return await node_type.resolve_connection(info, **kwargs)

        _annotate(
            resolve_both,
            {
                "info": Info,
                "after": str | None,
                "before": str | None,
                "first": int | None,
                "last": int | None,
                "filters": filter_type | None,
                "order": order_type | None,
                "return": return_annotation,
            },
        )
        return strawberry.field(resolver=resolve_both, **field_opts)

    if filter_type is not None:

        async def resolve_filters(
            root: Any,
            info: Any,
            after: Any = None,
            before: Any = None,
            first: Any = None,
            last: Any = None,
            filters: Any = strawberry.UNSET,
        ) -> Any:
            kwargs: dict[str, Any] = {
                "after": after,
                "before": before,
                "first": first,
                "last": last,
            }
            if filters is not strawberry.UNSET:
                kwargs["filters"] = filters
            return await node_type.resolve_connection(info, **kwargs)

        _annotate(
            resolve_filters,
            {
                "info": Info,
                "after": str | None,
                "before": str | None,
                "first": int | None,
                "last": int | None,
                "filters": filter_type | None,
                "return": return_annotation,
            },
        )
        return strawberry.field(resolver=resolve_filters, **field_opts)

    if order_type is not None:

        async def resolve_order(
            root: Any,
            info: Any,
            after: Any = None,
            before: Any = None,
            first: Any = None,
            last: Any = None,
            order: Any = strawberry.UNSET,
        ) -> Any:
            kwargs: dict[str, Any] = {
                "after": after,
                "before": before,
                "first": first,
                "last": last,
            }
            if order is not strawberry.UNSET:
                kwargs["order"] = order
            return await node_type.resolve_connection(info, **kwargs)

        _annotate(
            resolve_order,
            {
                "info": Info,
                "after": str | None,
                "before": str | None,
                "first": int | None,
                "last": int | None,
                "order": order_type | None,
                "return": return_annotation,
            },
        )
        return strawberry.field(resolver=resolve_order, **field_opts)

    async def resolve_plain(
        root: Any,
        info: Any,
        after: Any = None,
        before: Any = None,
        first: Any = None,
        last: Any = None,
    ) -> Any:
        return await node_type.resolve_connection(
            info,
            after=after,
            before=before,
            first=first,
            last=last,
        )

    _annotate(
        resolve_plain,
        {
            "info": Info,
            "after": str | None,
            "before": str | None,
            "first": int | None,
            "last": int | None,
            "return": return_annotation,
        },
    )
    return strawberry.field(resolver=resolve_plain, **field_opts)


async def mutation_node[TNode: BaseNodeType](
    info: Info,
    strawberry_type: type[TNode],
    node_id: str | UUID,
    *,
    field: str | None = None,
    access_filter: type[AccessControlFilter] | AccessControlFilter | None = None,
) -> TNode | None:
    """Alias of :func:`resolve_mutation_node` for discoverability next to field factories."""
    return await resolve_mutation_node(
        info,
        strawberry_type,
        node_id,
        field=field,
        access_filter=access_filter,
    )


async def mutation_nodes[TNode: BaseNodeType](
    info: Info,
    strawberry_type: type[TNode],
    node_ids: list[str | UUID],
    *,
    field: str | None = None,
    access_filter: type[AccessControlFilter] | AccessControlFilter | None = None,
) -> list[TNode | None]:
    """Alias of :func:`resolve_mutation_nodes`."""
    return await resolve_mutation_nodes(
        info,
        strawberry_type,
        node_ids,
        field=field,
        access_filter=access_filter,
    )

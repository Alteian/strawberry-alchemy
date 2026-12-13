import uuid  # noqa: TC003
from collections.abc import Callable, Iterable
from datetime import datetime  # noqa: TC003
from typing import Any, ClassVar, Self

import strawberry
from strawberry.relay import Node, NodeID
from strawberry.types import Info

from strawberry_alchemy.filtering.access_control import AccessControlFilter
from strawberry_alchemy.mapping import map_sqlalchemy_list_to_types
from strawberry_alchemy.mapping.output_normalization import (
    convert_nested_schema_fields,
    enrich_mapping_from_schema,
    get_type_init_params,
    normalize_unset_scalars_on_instance,
    prepare_output_constructor_data,
)
from strawberry_alchemy.optimizer import QueryOptimizer

from .connection import OptimizedListConnection, selection_requests_total_count
from .list_result import ListResult
from .node_config import NodeConfig


@strawberry.type
class BaseNodeType(Node):
    id: NodeID[uuid.UUID]
    created_at: datetime | None = strawberry.UNSET
    updated_at: datetime | None = strawberry.UNSET

    access_filter: ClassVar[type[AccessControlFilter] | AccessControlFilter]
    model_class: ClassVar[type[Any]]
    node_config: ClassVar[NodeConfig] = NodeConfig()
    CUSTOM_FILTERS: ClassVar[dict[str, Callable[..., Any]]] = {}
    _custom_filters_registry: ClassVar[dict[type[Any], dict[str, Callable[..., Any]]]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if not hasattr(cls, "access_filter"):
            raise NotImplementedError(f"Subclass '{cls.__name__}' must define an 'access_filter' ClassVar.")
        access = cls.access_filter
        model_class = getattr(access, "model_class", None)
        if model_class is None:
            raise NotImplementedError(f"Subclass '{cls.__name__}' access_filter must define model_class.")
        cls.model_class = model_class
        # Prefer explicit registry; otherwise wire CUSTOM_FILTERS → optimizer registry shape.
        if cls.__dict__.get("CUSTOM_FILTERS") and "_custom_filters_registry" not in cls.__dict__:
            cls._custom_filters_registry = {cls.model_class: dict(cls.CUSTOM_FILTERS)}

    def __post_init__(self) -> None:
        normalize_unset_scalars_on_instance(self, type(self))

    @classmethod
    def from_schema(cls, schema: Any, **kwargs: Any) -> Self:
        init_params = get_type_init_params(cls)

        exclude = kwargs.pop("exclude", None)
        seen: set[int] = set(kwargs.pop("_nested_conversion_seen", None) or ())
        skip_keys = set(kwargs)
        exclude_set = set(exclude) if exclude else None

        schema_data = schema.model_dump(exclude_unset=True, exclude=exclude)
        mapped_data = {k: v for k, v in schema_data.items() if k in init_params}
        mapped_data.update(kwargs)
        enrich_mapping_from_schema(schema, mapped_data, init_params, exclude=exclude_set)
        convert_nested_schema_fields(
            cls,
            mapped_data,
            source_schema=schema,
            skip_keys=skip_keys,
            seen=seen | {id(schema)},
        )
        mapped_data = prepare_output_constructor_data(
            cls,
            mapped_data,
            init_params=init_params,
        )
        instance = cls(**mapped_data)
        return instance

    @classmethod
    async def _get_optimized_result(
        cls,
        info: Info,
        access_filter: type[AccessControlFilter] | AccessControlFilter | None = None,
        *,
        acquire_lock: bool = True,
        **query_kwargs: Any,
    ) -> Any:
        session = await info.context.get_session()
        optimizer = QueryOptimizer(info, session)
        optimizer.register_access_filter(
            cls.model_class,
            access_filter if access_filter is not None else cls.access_filter,
        )

        async def _run() -> Any:
            return await optimizer.optimize_query(model=cls.model_class, strawberry_type=cls, **query_kwargs)

        # Mutations often already hold ``db_execution_lock`` for the whole member;
        # ``asyncio.Lock`` is not re-entrant — pass ``acquire_lock=False`` there.
        if acquire_lock:
            async with info.context.db_execution_lock:
                return await _run()
        return await _run()

    @classmethod
    async def resolve_node(  # type: ignore[override]  # strawberry-alchemy omits Relay required=; uses optimizer API
        cls,
        node_id: str,
        *,
        info: Info,
        access_filter: type[AccessControlFilter] | AccessControlFilter | None = None,
        target_field_path: str | None = None,
        acquire_lock: bool = True,
    ) -> Self | None:
        """Load one node for the current GraphQL selection.

        ``target_field_path``
            Drill into a nested selection (e.g. ``\"company\"`` under
            ``... on UpdateXSuccess { company { ... } }``). Omit when the
            field's selection *is* this node type.
        ``acquire_lock``
            Take ``info.context.db_execution_lock`` (default). Set ``False`` when
            the caller already holds that lock (typical root mutation members).
        """
        resolved = await cls.resolve_nodes(
            info=info,
            node_ids=[node_id],
            access_filter=access_filter,
            target_field_path=target_field_path,
            acquire_lock=acquire_lock,
        )
        return resolved[0]

    @classmethod
    async def resolve_nodes(  # type: ignore[override]  # strawberry-alchemy uses positional info + optimizer API
        cls,
        info: Info,
        node_ids: Iterable[str],
        access_filter: type[AccessControlFilter] | AccessControlFilter | None = None,
        *,
        target_field_path: str | None = None,
        acquire_lock: bool = True,
        **kwargs: Any,
    ) -> list[Self | None]:
        id_list = [str(nid) for nid in node_ids]
        if not id_list:
            return []
        result = await cls._get_optimized_result(
            info,
            access_filter=access_filter,
            acquire_lock=acquire_lock,
            node_ids=id_list,
            return_selected_fields=True,
            target_field_path=target_field_path,
            **kwargs,
        )
        mapped = await map_sqlalchemy_list_to_types(result.items, info, cls, result.selected_fields)
        by_id: dict[str, Self] = {}
        for item in mapped:
            raw_id = getattr(item, "id", None)
            if raw_id is None:
                continue
            node_id_attr = getattr(raw_id, "node_id", None)
            key = str(node_id_attr if node_id_attr is not None else raw_id)
            by_id[key] = item
        return [by_id.get(nid) for nid in id_list]

    @classmethod
    async def resolve_list(cls, info: Info, filters: Any = strawberry.UNSET, **kwargs: Any) -> ListResult[Self]:
        access_filter = kwargs.pop("access_filter", None)
        if kwargs.get("limit") is None:
            kwargs["limit"] = info.schema.config.relay_max_results
        want_total = kwargs.pop("return_total_count", None)
        if want_total is None:
            want_total = selection_requests_total_count(info)
        result = await cls._get_optimized_result(
            info,
            access_filter=access_filter,
            filters=filters,
            return_total_count=want_total,
            return_selected_fields=True,
            **kwargs,
        )
        types = await map_sqlalchemy_list_to_types(result.items, info, cls, result.selected_fields)
        return ListResult(items=types, total_count=result.total_count if want_total else strawberry.UNSET)

    @classmethod
    async def resolve_connection(cls, info: Info, **kwargs: Any) -> OptimizedListConnection[Self]:
        access_filter = kwargs.pop("access_filter", None)
        session = await info.context.get_session()
        optimizer = QueryOptimizer(info, session)
        optimizer.register_access_filter(
            cls.model_class,
            access_filter if access_filter is not None else cls.access_filter,
        )
        async with info.context.db_execution_lock:
            return await OptimizedListConnection.resolve_connection(
                optimizer=optimizer,
                model=cls.model_class,
                graphql_type=cls,
                info=info,
                strawberry_type=cls,
                **kwargs,
            )

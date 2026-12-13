# Queries

`BaseNodeType` ships four classmethods that turn the GraphQL selection set into
one optimized SQLAlchemy query and map rows back to Strawberry types. Each
registers the type's `access_filter` with the optimizer automatically.

## Context prerequisites

Resolvers need the [context contract](getting-started.md#context-contract):
`get_session()`, `identity` / `user`, and `db_execution_lock`.

## `resolve_node`

Fetch a single row by UUID string (usually `GlobalID.node_id`).

```python
@strawberry.field
async def node(self, info: Info, id: GlobalID) -> PostType | None:
    return await PostType.resolve_node(node_id=id.node_id, info=info)
```

Optional per-call override:

```python
await PostType.resolve_node(
    node_id=id.node_id,
    info=info,
    access_filter=AdminPostAccessFilter,
)
```

Returns `None` when missing or filtered out by ACL.

## `resolve_nodes`

Batch fetch by IDs (**input order preserved**; missing or ACL-hidden slots are
`None` — DataLoader-safe):

```python
await PostType.resolve_nodes(info=info, node_ids=["…", "…"])
```

Also used internally by `RelationAccessFilter` when falling back from a foreign
key on mutation `to_type` paths.

## `resolve_list`

Offset/limit listing with filters, ordering, and total count. When `limit` is
omitted / `None`, it defaults to `info.schema.config.relay_max_results` (same
cap as Relay connections).

```python
from strawberry_alchemy import list_field

# Preferred: field factory
list = list_field(PostType, filters=PostFilter, order=PostOrder)

# Or call the classmethod directly:
@strawberry.field
async def list(
    self,
    info: Info,
    limit: int | None = None,
    offset: int | None = None,
    filters: PostFilter | None = strawberry.UNSET,
) -> ListResult[PostType]:
    return await PostType.resolve_list(
        info=info,
        limit=limit,
        offset=offset,
        filters=filters,
    )
```

Extra keyword arguments are forwarded to `QueryOptimizer.optimize_query`
(`order=`, `return_total_count=`, `access_filter=`, …). `totalCount` is counted
only when selected (or when `return_total_count=True`).

## `resolve_connection`

Relay connection pagination (`after` / `before` / `first` / `last`) with
honest `totalCount` (auto-detected from the selection set; override with
`return_total_count=`). When `first`/`last` are omitted, the page is capped to
`relay_max_results`.

```python
from strawberry_alchemy import connection_field

connection = connection_field(PostType, filters=PostFilter, order=PostOrder)
```

See [Utility resolvers](utility-resolvers.md) for `node_field` / `list_field` /
`connection_field`.

## Per-call ACL

All four resolvers accept `access_filter=` to override the type ClassVar for that
call only. Use this for admin/ elevating views without forking the GraphQL type.

## Using `QueryOptimizer` directly

When you need a custom path (shared session, manual mapping), construct the
optimizer yourself:

```python
from strawberry_alchemy import QueryOptimizer, map_sqlalchemy_list_to_types


async def _get_optimized_result(cls, info: Info, **kwargs):
    session = await info.context.get_shared_session()  # app-specific
    optimizer = QueryOptimizer(info, session)
    optimizer.register_access_filter(cls.model_class, cls.access_filter)
    result = await optimizer.optimize_query(
        cls.model_class,
        strawberry_type=cls,
        **kwargs,
    )
    items = await map_sqlalchemy_list_to_types(
        result.items, info, cls, result.selected_fields
    )
    return result, items
```

See [Recipes: shared vs tenant sessions](recipes.md#shared-vs-tenant-sessions).

## Pagination notes

Nested list caps (`NodeConfig` / `MaxItems` / `NestedListResult`) and Relay
connections are **different** mechanisms:

| Surface | How it is restricted |
|---|---|
| Nested to-many (`NestedListResult` / bare `list[T]` via selectin) | `NodeConfig` / `MaxItems` (default 100; N+1 → `hasMore`) |
| Top-level Relay (`resolve_connection` / `OptimizedListConnection`) | Client `first` / `last`, or default page of `relay_max_results` when both omitted; hard-capped by `StrawberryConfig(relay_max_results=…)` (Strawberry default **100**) |
| Top-level list (`resolve_list`) | `limit=` on the resolve call; defaults to `relay_max_results` when omitted |

`NodeConfig` does **not** apply to connections. Connection page size +
`hasNextPage` come from `SliceMetadata` → `optimize_query(..., limit=fetch_limit)`.
`totalCount` (lists and connections) runs a COUNT only when selected (or when
`return_total_count=True`).

```python
import strawberry
from strawberry.schema.config import StrawberryConfig

schema = strawberry.Schema(
    query=Query,
    config=StrawberryConfig(relay_max_results=50),
)
```

**Production pattern**

- Nested collections → `NestedListResult` + `NodeConfig` / `MaxItems`
- Large or scrollable sets → top-level (or dedicated) **connection** field with
  `first` / cursors
- Many-to-many (`secondary=`) nested edges are not capped by `NodeConfig` —
  prefer a connection-style field or an explicit filtered prefetch

Also:

- Prefer Relay connections for infinite scroll; use `ListResult` for simple
  admin tables.
- Soft-deleted rows are not filtered by the optimizer itself — apply
  `deleted_at IS NULL` in your `AccessControlFilter` or repository list helpers
  when needed.

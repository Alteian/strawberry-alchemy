# Utility resolvers

Field factories and input helpers that cut the boilerplate around
`BaseNodeType.resolve_*`. Prefer these in new code; the classmethods remain the
underlying API.

## Field factories

```python
import strawberry
from strawberry_alchemy import connection_field, list_field, node_field

from .filters import PostFilter, PostOrder
from .types import PostType


@strawberry.type
class PostQueries:
    node = node_field(PostType)
    list = list_field(PostType, filters=PostFilter, order=PostOrder)
    connection = connection_field(PostType, filters=PostFilter, order=PostOrder)
```

| Helper | Wraps |
|---|---|
| `node_field(Type)` | `Type.resolve_node` (`id: GlobalID`) |
| `list_field(Type, filters=…, order=…)` | `Type.resolve_list` |
| `connection_field(Type, filters=…, order=…)` | `Type.resolve_connection` |
| `mutation_node(info, Type, id, …)` | alias of `resolve_mutation_node` |
| `mutation_nodes(…)` | alias of `resolve_mutation_nodes` |

`filters=` / `order=` are optional. Omit them when the field should not expose
those GraphQL arguments.

## Filter and order scaffolding

```python
import strawberry
from strawberry_alchemy import StringFilter, filter_from_model, filter_input, order_input
from strawberry_alchemy.filtering import IDFilter


@filter_input
class PostFilter:
    title: StringFilter | None = strawberry.UNSET
    user_id: IDFilter | None = strawberry.UNSET
    title_search: str | None = strawberry.UNSET


PostOrder = order_input("title", "created_at", "updated_at", name="PostOrder")

# Or generate from a SQLAlchemy model (see Filtering):
# PostFilter = filter_from_model(Post, extra={"title_search": str | None})
```

`@filter_input` is a drop-in for `@strawberry.input` that injects recursive
`AND` / `OR` list fields. Hand-written nesting still works.

`order_input(*fields)` builds a Strawberry input whose fields are
`Ordering | None`, matching `QueryOptimizer.process_order`.
`filter_from_model` / `order_from_model` generate the same shapes from mapped columns.

## Connection args

```python
from strawberry_alchemy import normalize_connection_args

args = normalize_connection_args(first=100, max_results=50)  # clamps to 50
# raises ConnectionArgsError if both first and last are set
```

## Context Protocol

```python
from strawberry_alchemy import AlchemyContext
```

`AlchemyContext` is a `typing.Protocol` for `info.context`:

- `async get_session() -> AsyncSession`
- `db_execution_lock: asyncio.Lock`
- plus `identity` and/or `user` for ACL (not required on the Protocol itself)

See [Getting started — Context contract](getting-started.md#context-contract).

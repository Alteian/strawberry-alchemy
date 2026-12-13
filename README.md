# strawberry-alchemy

<p align="center">
  <em>Batteries-included toolkit for building <strong>Strawberry GraphQL</strong> APIs backed by <strong>SQLAlchemy</strong></em>
</p>

<p align="center">
  <a href="https://github.com/Alteian/strawberry-alchemy/actions/workflows/ci.yml"><img src="https://github.com/Alteian/strawberry-alchemy/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/strawberry-alchemy"><img src="https://img.shields.io/pypi/v/strawberry-alchemy?color=%2334D058&label=pypi" alt="PyPI version"></a>
  <a href="https://pypi.org/project/strawberry-alchemy"><img src="https://img.shields.io/pypi/pyversions/strawberry-alchemy.svg?color=%2334D058" alt="Python versions"></a>
  <a href="https://github.com/Alteian/strawberry-alchemy/blob/master/LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow.svg" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="https://deepwiki.com/Alteian/strawberry-alchemy"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></a>
</p>

---

**Source Code**: [https://github.com/Alteian/strawberry-alchemy](https://github.com/Alteian/strawberry-alchemy)

**Documentation**: [https://alteian.github.io/strawberry-alchemy/](https://alteian.github.io/strawberry-alchemy/) · [docs/](docs/index.md)

**Status**: Beta on PyPI (`0.14.x`)

---

## What is it?

strawberry-alchemy turns a GraphQL selection set into **one** optimized SQLAlchemy
query (eager loads, deferred columns, SQL annotations), then wraps the rest of a
typical async API: filters, Relay pagination, repositories, ACL, permissions,
and optional architecture helpers.

| You get | How |
|---|---|
| No N+1 | Nested selections → `joinedload` (to-one) / `selectinload` (to-many) |
| Less over-fetch | Unselected columns → `defer()` |
| Computed fields | `@optimize_field(AnnotateExists / Count / …)` |
| Filters | `FilterBuilder` + `@filter_input` / `filter_from_model` |
| Relay | Honest `totalCount`, capped pages, `connection_field` |
| CRUD | `BaseRepository` + `BaseSchema` / `mutation_node` |
| Row ACL | `AccessControlFilter` (+ optional Postgres RLS GUCs) |
| Ops | Analytics connectors, OTel extra, MkDocs site |
| App layer | CQRS bus, UoW/outbox, sagas, DI, idempotency, Result → GraphQL |

## Installation

```bash
pip install strawberry-alchemy
# optional OpenTelemetry connector:
pip install 'strawberry-alchemy[otel]'
# or
uv add strawberry-alchemy
```

Requires Python `>= 3.13`, Strawberry GraphQL `>= 0.341.3`,
`sqlalchemy[asyncio] >= 2.1.9`, Pydantic `>= 2.14`.

---

## How a request flows

```mermaid
flowchart LR
  Client[GraphQL client] --> Field["node_field / list_field / connection_field"]
  Field --> Resolve["BaseNodeType.resolve_*"]
  Resolve --> Opt[QueryOptimizer]
  Opt --> ACL[AccessControlFilter]
  Opt --> Filters[FilterBuilder]
  Opt --> Hints["@optimize_field hints"]
  Opt --> SQL[One SQLAlchemy query]
  SQL --> Map[map_sqlalchemy_to_type]
  Map --> Type[BaseNodeType]
```

1. Context provides `get_session()`, `identity`/`user`, and `db_execution_lock`.
2. A field factory (or hand-written resolver) calls `resolve_node` / `resolve_list` /
   `resolve_connection`.
3. `QueryOptimizer` reads the selection set, applies ACL + filters + hints, runs
   one query, and maps rows back to Strawberry types.
4. Mutations write via `BaseRepository`, then re-materialize payloads with
   `mutation_node` (optimizer-backed, under the DB lock).

---

## End-to-end flow (minimal blog)

Copy-pasteable modules that stay in sync with the library live in
[`examples/blog`](examples/blog). Below is the same shape, condensed.

### 1. Context (`AlchemyContext`)

```python
import asyncio
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class User:
    id: UUID


@dataclass
class Context:
    session: AsyncSession
    user: User | None
    db_execution_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def get_session(self) -> AsyncSession:
        return self.session

    @property
    def identity(self):
        async def _id():
            return self.user

        return _id()
```

### 2. Model + row ACL

```python
from typing import Any
from strawberry_alchemy import AccessControlFilter


class PostAccessFilter(AccessControlFilter):
    model_class = Post  # your SQLAlchemy model

    @staticmethod
    async def apply_filter(query: Any, model: type[Any], context_user: Any) -> Any:
        if context_user is None:
            return query.where(False)
        return query.where(model.user_id == context_user.id)
```

### 3. GraphQL type

```python
import strawberry
from typing import ClassVar
from strawberry_alchemy import AnnotateExists, BaseNodeType, optimize_field


@strawberry.type
class PostType(BaseNodeType):
    access_filter: ClassVar[type[PostAccessFilter]] = PostAccessFilter

    title: str | None = strawberry.UNSET
    body: str | None = strawberry.UNSET

    @strawberry.field
    @optimize_field(AnnotateExists("comments"))
    async def has_comments(self) -> bool:
        return bool(getattr(self, "_comments_exists", False))
```

### 4. Filters (hand-written or generated)

```python
import strawberry
from strawberry_alchemy import (
    StringFilter,
    filter_from_model,
    filter_input,
    order_from_model,
    order_input,
)

# Hand-written:
@filter_input
class PostFilter:
    title: StringFilter | None = strawberry.UNSET
    title_search: str | None = strawberry.UNSET

PostOrder = order_input("title", "created_at", name="PostOrder")

# Or from the model:
PostFilter = filter_from_model(Post, exclude={"deleted_at"}, extra={"title_search": str | None})
PostOrder = order_from_model(Post, include={"title", "created_at", "updated_at"})
```

CLI:

```bash
strawberry-alchemy codegen-filters myapp.models:Post -o myapp/filters_gen.py --exclude deleted_at
```

### 5. Queries (field factories)

```python
import strawberry
from strawberry_alchemy import connection_field, list_field, node_field


@strawberry.type
class PostQueries:
    node = node_field(PostType)
    list = list_field(PostType, filters=PostFilter, order=PostOrder)
    connection = connection_field(PostType, filters=PostFilter, order=PostOrder)


@strawberry.type
class Query:
    @strawberry.field
    def posts(self) -> PostQueries:
        return PostQueries()
```

Example GraphQL:

```graphql
query {
  posts {
    list(filters: { title: { icontains: "alchemy" } }, order: { createdAt: DESC }, limit: 20) {
      items { id title hasComments }
      totalCount
    }
    connection(first: 10) {
      totalCount
      edges { node { title } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
```

### 6. Mutations (repository + optimized payload)

```python
import strawberry
from strawberry.types import Info
from strawberry_alchemy import mutation_node


@strawberry.mutation
async def create_post(self, info: Info, input: CreatePostInput) -> PostType:
    session = await info.context.get_session()
    user = await info.context.identity
    schema = PostSchema.from_input(input, user_id=user.id)
    created = await PostRepository(session).create(schema=schema)
    async with info.context.db_execution_lock:
        resolved = await mutation_node(info, PostType, created.id)
    assert resolved is not None
    return resolved
```

---

## Feature overview

### Query optimizer & `@optimize_field`

Selection set drives loading. Declarative hints attach SQL side-effects to fields:

```python
from strawberry_alchemy import AnnotateCount, PrefetchRelated, optimize_field

@strawberry.field
@optimize_field(AnnotateCount("comments", to_attr="_comment_count"))
def comment_count(self) -> int:
    return int(getattr(self, "_comment_count", 0) or 0)
```

Also available: `AnnotateExists`, `AnnotateAnyExists`, `AnnotateCustom`,
`AnnotateAncestry`, `SelectColumns`, `PrefetchRelated`, nested list caps via
`NodeConfig` / `MaxItems`.

### Filtering & ordering

`FilterBuilder` turns Strawberry inputs into `WHERE` (`AND`/`OR`, relations,
custom callables, JSONB). Operator inputs: `StringFilter`, `IntFilter`,
`FloatFilter`, `DecimalFilter`, `BooleanFilter`, `DateFilter`, `DateTimeFilter`,
`IDFilter`, `EnumFilter`, `JSONFilter`.

Clamp Relay args when you need explicit validation:

```python
from strawberry_alchemy import normalize_connection_args

args = normalize_connection_args(first=100, max_results=50)  # → first=50
```

### Repository & schema mapping

```python
from typing import ClassVar
from strawberry_alchemy import BaseRepository, BaseSchema


class PostSchema(BaseSchema):
    id: uuid.UUID | None = None
    user_id: uuid.UUID
    title: str
    body: str


class PostRepository(BaseRepository[Post, PostSchema]):
    model_cls: ClassVar = Post
    schema_cls: ClassVar = PostSchema
    soft_delete_field: ClassVar[str | None] = "deleted_at"
```

Supports soft-delete, relation add/remove, `DeletionReport` / `BaseDeletionHandler`,
and `should_commit=False` for outer transactions.

### Permissions

```python
from strawberry_alchemy import IsAuthenticated, OwnerPermission, prepare_mutation_resources

await prepare_mutation_resources(
    info,
    {"post_id": input.id},
    loaders={"post_id": repo.get_by_id},
    permissions=[
        IsAuthenticated(),
        OwnerPermission(owner_field="user_id", resource_key="post_id"),
    ],
)
```

### Analytics

```python
from strawberry_alchemy import (
    AlchemyAnalyticsExtension,
    LoggingConnector,
    configure_analytics,
)

configure_analytics(connectors=[LoggingConnector()])
schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    extensions=[lambda: AlchemyAnalyticsExtension(include_in_response=False)],
)
```

### Architecture helpers (optional)

Thin building blocks — not a second framework:

```python
from strawberry_alchemy import (
    AggregateRoot,
    AtomicUnitOfWork,
    CallbackOutbox,
    Container,
    DomainError,
    DomainErrorGQL,
    Saga,
    err,
    inject,
    map_result,
    mutation_union,
    ok,
    step,
    transactional,
)

# Same-TX write + outbox
async with AtomicUnitOfWork(session, outbox=CallbackOutbox(write_rows)) as uow:
    await repo.create(schema, should_commit=False)
    uow.collect_from(aggregate)
    await uow.commit()

# Expected errors as GraphQL unions
CreateResult = mutation_union(PostType, DomainErrorGQL, name="CreatePostResult")
return map_result(ok(node), ok=lambda n: n)
# or: map_result(err(DomainError("CONFLICT", "exists")), ok=...)

# Compensating saga
await Saga(steps=[
    step("reserve", reserve, compensate=release),
    step("charge", charge, compensate=refund),
]).execute()

# Light DI
c = Container()
c.register(PostRepository, lambda: PostRepository(session))

@inject
def use_case(repo: PostRepository) -> None: ...
```

Idempotent mutations and batch writes:

```python
from strawberry_alchemy import InMemoryIdempotencyStore, batch_create, idempotent

store = InMemoryIdempotencyStore()  # swap for Redis/DB in production

@idempotent(store)
async def create_post(*, title: str, idempotency_key: str | None = None): ...

await batch_create(repo.create, schemas, info=info, node_type=PostType)
```

---

## Documentation

| Page | Topic |
|---|---|
| [Getting started](docs/getting-started.md) | Full walkthrough |
| [Utility resolvers](docs/utility-resolvers.md) | Field factories, filters, context |
| [Filtering](docs/filtering.md) | FilterBuilder + codegen / CLI |
| [Query optimizer](docs/query-optimizer.md) | Hints, analyzer |
| [Types and models](docs/types-and-models.md) | `BaseNodeType`, connections, caps |
| [Repository](docs/repository.md) | CRUD, soft-delete, deletion |
| [Permissions](docs/permissions.md) | Mutation ACL helpers |
| [Analytics](docs/analytics.md) | Connectors, OTel, extension |
| [Architecture](docs/architecture.md) | DDD/CQRS, atomicity, sagas, DI, Results |
| [Recipes](docs/recipes.md) | Production wrapping patterns |
| [API reference](docs/api-reference.md) | Public exports |
| [Roadmap](docs/roadmap.md) | Done / later |

Site: [https://alteian.github.io/strawberry-alchemy/](https://alteian.github.io/strawberry-alchemy/)

## Example project

[`examples/blog`](examples/blog) — ACL, generated filters, field factories,
`mutation_node`, soft-delete, deletion handler, `create_post_atomic` (UoW + Result union).

```bash
make test ARGS="tests/examples"
```

## Development

Tool versions are pinned in [`mise.toml`](mise.toml) (same pins CI uses). Tasks
stay in Make.

```bash
git clone https://github.com/Alteian/strawberry-alchemy.git
cd strawberry-alchemy
mise install
make sync && make doctor
make ci
```

Docs: `make docs` / `make docs-serve`. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)

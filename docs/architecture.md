# Architecture helpers (DDD / CQRS / Hexagonal / SPLE)

Optional building blocks for structuring GraphQL + SQLAlchemy backends. These are
**not** a full framework — thin protocols, an in-process bus, unit-of-work, feature
flags, and preparation helpers that sit next to `BaseNodeType` / `BaseRepository`.

## Results

```python
from strawberry_alchemy import DomainError, MutationOutcome, err, ok

result = ok({"id": "…"})
failure = err(DomainError("CONFLICT", "already exists"))
outcome = MutationOutcome(payload=post, events=aggregate.pull_events())
```

## DDD

```python
from strawberry_alchemy import AggregateRoot, DomainEvent

class PostAggregate(AggregateRoot):
    def publish(self) -> None:
        self.record(DomainEvent("PostPublished", aggregate_id=self.id))
```

`Identifiable` / `ValueObject` are marker protocols for typing.

## CQRS

```python
from dataclasses import dataclass
from strawberry_alchemy import command_handler, get_command_bus, query_handler

@dataclass
class CreatePost:
    title: str
    actor_user_id: str | None = None

@command_handler(CreatePost)
async def handle_create(cmd: CreatePost) -> str:
    ...

bus = get_command_bus()
post_id = await bus.execute(CreatePost(title="Hi"))
```

`query_handler` / `bus.ask` mirror the read side. Use `MessageBus()` directly in
tests instead of the process default (`reset_command_bus()`).

## Hexagonal

```python
from strawberry_alchemy import AdapterContext, UnitOfWork, provide, unit_of_work

async with unit_of_work(session) as uow:
    await repo.create(schema, should_commit=False)
    await uow.commit()

adapter = await AdapterContext.from_info(info)  # session + identity + tenant_id

@provide
def post_repository(session):
    return PostRepository(session)
```

`Port` / `InboundPort` / `OutboundPort` are marker protocols for typing ports.

## SPLE (product variability)

```python
from strawberry_alchemy import ExtensionPoint, Feature, feature_required, get_feature_registry

features = get_feature_registry()
features.register(Feature("comments", default_enabled=True))

@feature_required("comments")
async def list_comments(...):
    ...

ExtensionPoint("payment_gateway").bind(StripeAdapter())
gateway = ExtensionPoint("payment_gateway").resolve()
```

## Decorators

| Decorator | Role |
|---|---|
| `@transactional()` | Commit (or nested SAVEPOINT) around a use-case |
| `@with_db_lock` | Hold `info.context.db_execution_lock` |
| `@after_write_resolve(NodeType)` | After write, return optimizer-backed node |

## Preparation

```python
from strawberry_alchemy import prepare_command, prepare_mutation

cmd, meta = await prepare_command(info, CreatePostCommand, input)
# injects actor_user_id / tenant_id when present on the model

prepared = await prepare_mutation(
    info,
    input_data={"post_id": input.id},
    loaders={"post_id": repo.get_by_id},
    permissions=[IsAuthenticated(), OwnerPermission(...)],
    command_cls=UpdatePostCommand,
    command_input=input,
)
```

`prepare_mutation` combines adapter context, `prepare_mutation_resources`, and
optional command building into one step.

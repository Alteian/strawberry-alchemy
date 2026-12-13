from __future__ import annotations

import strawberry
from strawberry.relay import GlobalID
from strawberry.types import Info

from strawberry_alchemy import (
    AggregateRoot,
    AtomicUnitOfWork,
    CallbackOutbox,
    DomainError,
    DomainErrorGQL,
    DomainEvent,
    err,
    map_result,
    mutation_node,
    mutation_union,
    ok,
)
from strawberry_alchemy.permissions import IsAuthenticated, OwnerPermission, prepare_mutation_resources

from .deletion import PostDeletionHandler
from .repositories import PostRepository
from .schemas import PostSchema
from .types import PostType

CreatePostResult = mutation_union(PostType, DomainErrorGQL, name="CreatePostResult")


@strawberry.input
class CreatePostInput:
    title: str
    body: str


@strawberry.input
class UpdatePostInput:
    id: GlobalID
    title: str
    body: str


@strawberry.input
class DeletePostInput:
    id: GlobalID


@strawberry.type
class PostMutations:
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

    @strawberry.mutation
    async def create_post_atomic(self, info: Info, input: CreatePostInput) -> CreatePostResult:
        """Architecture-style create: same-TX outbox + Result → union mapping."""
        if not input.title.strip():
            return map_result(
                err(DomainError("VALIDATION", "title required")),
                ok=lambda node: node,
            )

        session = await info.context.get_session()
        user = await info.context.identity
        schema = PostSchema.from_input(input, user_id=user.id)
        outbox_events: list[DomainEvent] = []

        async def _sink(_session: object, events: object) -> None:
            outbox_events.extend(events)  # type: ignore[arg-type]

        aggregate = AggregateRoot()
        async with AtomicUnitOfWork(session, outbox=CallbackOutbox(_sink)) as uow:
            created = await PostRepository(session).create(schema=schema, should_commit=False)
            aggregate.id = created.id
            aggregate.record(DomainEvent("PostCreated", aggregate_id=created.id, payload={"title": created.title}))
            uow.collect_from(aggregate)
            await uow.commit()

        assert len(outbox_events) == 1

        async with info.context.db_execution_lock:
            resolved = await mutation_node(info, PostType, created.id)
        assert resolved is not None
        return map_result(ok(resolved), ok=lambda node: node)

    @strawberry.mutation
    async def update_post(self, info: Info, input: UpdatePostInput) -> PostType:
        session = await info.context.get_session()
        schema = PostSchema.from_input(
            input,
            user_id=(await info.context.identity).id,
        )
        result = await PostRepository(session).update(schema=schema)
        async with info.context.db_execution_lock:
            resolved = await mutation_node(info, PostType, result.id)
        assert resolved is not None
        return resolved

    @strawberry.mutation
    async def delete_post(self, info: Info, input: DeletePostInput) -> bool:
        session = await info.context.get_session()
        repo = PostRepository(session, deletion_handler=PostDeletionHandler())
        schema = PostSchema.from_input(input)
        await prepare_mutation_resources(
            info,
            {"post_id": input.id},
            loaders={"post_id": lambda value: repo.get_by_id(value)},
            permissions=[
                IsAuthenticated(),
                OwnerPermission(owner_field="user_id", resource_key="post_id"),
            ],
        )
        report = await repo.delete(id=schema.id, strict=False)
        return not report.has_failures


@strawberry.type
class Mutation:
    @strawberry.field
    def posts(self) -> PostMutations:
        return PostMutations()

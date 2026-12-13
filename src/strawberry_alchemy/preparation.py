"""Preparation helpers for GraphQL → application-layer handoff."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from strawberry_alchemy.architecture.cqrs import CommandMeta
from strawberry_alchemy.architecture.hexagonal import AdapterContext
from strawberry_alchemy.permissions.mutations import prepare_mutation_resources
from strawberry_alchemy.schema.base import schema_from_input

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence
    from uuid import UUID

    from strawberry.types import Info

    from strawberry_alchemy.permissions.resource_bag import ResourceInstances


@dataclass(frozen=True, slots=True)
class PreparedMutation:
    """Bundle produced before a CQRS command / use-case runs."""

    adapter: AdapterContext
    resources: ResourceInstances | None
    command: Any | None
    meta: CommandMeta


async def resolve_actor(info: Info) -> Any | None:
    """Await ``identity`` / ``user`` from GraphQL context."""
    context = info.context
    identity = getattr(context, "identity", None)
    if identity is None:
        return getattr(context, "user", None)
    if hasattr(identity, "__await__"):
        return await identity
    return identity


async def prepare_command[T: BaseModel](
    info: Info,
    command_cls: type[T],
    input: Any,  # noqa: A002
    *,
    inject_actor: bool = True,
    actor_field: str = "actor_user_id",
    tenant_field: str | None = "tenant_id",
    extra_kwargs: Mapping[str, Any] | None = None,
) -> tuple[T, CommandMeta]:
    """Build a Pydantic command from GraphQL input + actor/tenant injection.

    Typical mutation::

        cmd, meta = await prepare_command(info, CreatePostCommand, input)
        outcome = await bus.execute(cmd)
    """
    kwargs: dict[str, Any] = dict(extra_kwargs or {})
    actor = await resolve_actor(info) if inject_actor else None
    actor_id = getattr(actor, "id", None) if actor is not None else None
    if inject_actor and actor_field in command_cls.model_fields and actor_field not in kwargs:
        kwargs[actor_field] = actor_id

    adapter = await AdapterContext.from_info(info)
    if tenant_field and tenant_field in command_cls.model_fields and tenant_field not in kwargs:
        kwargs[tenant_field] = adapter.tenant_id

    command = schema_from_input(command_cls, input, **kwargs)
    meta = CommandMeta(
        actor_id=actor_id,
        tenant_id=adapter.tenant_id,
        extras=dict(extra_kwargs or {}),
    )
    return command, meta


async def prepare_mutation(
    info: Info,
    *,
    input_data: Mapping[str, Any] | None = None,
    loaders: Mapping[str, Callable[[UUID], Awaitable[Any]]] | None = None,
    permissions: Sequence[Any] | None = None,
    id_fields: list[str] | None = None,
    command_cls: type[BaseModel] | None = None,
    command_input: Any = None,
    inject_actor: bool = True,
    actor_field: str = "actor_user_id",
    tenant_field: str | None = "tenant_id",
    extra_kwargs: Mapping[str, Any] | None = None,
) -> PreparedMutation:
    """One-stop preparation: adapter context, optional ACL bag, optional command.

    Combines ``AdapterContext.from_info``, ``prepare_mutation_resources``, and
    ``prepare_command`` so mutation resolvers stay thin.
    """
    adapter = await AdapterContext.from_info(info)
    resources: ResourceInstances | None = None
    if loaders is not None and permissions is not None:
        resources = await prepare_mutation_resources(
            info,
            dict(input_data or {}),
            loaders=loaders,
            permissions=permissions,
            id_fields=id_fields,
        )

    command = None
    meta = CommandMeta(actor_id=getattr(adapter.identity, "id", None), tenant_id=adapter.tenant_id)
    if command_cls is not None:
        if command_input is None:
            raise TypeError("prepare_mutation(command_cls=...) requires command_input=")
        command, meta = await prepare_command(
            info,
            command_cls,
            command_input,
            inject_actor=inject_actor,
            actor_field=actor_field,
            tenant_field=tenant_field,
            extra_kwargs=extra_kwargs,
        )

    return PreparedMutation(adapter=adapter, resources=resources, command=command, meta=meta)

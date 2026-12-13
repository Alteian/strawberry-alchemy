"""Decorators for GraphQL / application-service boundaries."""

from __future__ import annotations

import functools
from typing import TYPE_CHECKING, Any, ParamSpec, TypeVar, cast

from strawberry.types import Info

from strawberry_alchemy.types.mutation_resolve import resolve_mutation_node

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

P = ParamSpec("P")
R = TypeVar("R")


def _find_info(*args: Any, **kwargs: Any) -> Info | None:
    info = kwargs.get("info")
    if info is not None and (isinstance(info, Info) or hasattr(info, "context")):
        return cast("Info", info)
    for arg in args:
        if isinstance(arg, Info) or (hasattr(arg, "context") and type(arg).__name__ == "Info"):
            return cast("Info", arg)
    return None


def transactional(
    *,
    commit: bool = True,
    nested: bool = False,
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """Run an async function inside a session transaction.

    Expects ``session`` as a keyword argument (or finds ``info.context`` session)::

        @transactional()
        async def create_post(*, session, schema):
            return await repo.create(schema, should_commit=False)
    """

    def decorator(fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @functools.wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            call_kwargs: dict[str, Any] = dict(kwargs)
            session: Any = call_kwargs.get("session")
            if session is None:
                info = _find_info(*args, **kwargs)
                if info is not None:
                    session = await info.context.get_session()
                    call_kwargs["session"] = session
            if session is None:
                raise TypeError("@transactional requires session= or info= with get_session()")

            bound: Callable[..., Awaitable[R]] = fn
            if nested:
                async with session.begin_nested():
                    result = await bound(*args, **call_kwargs)
            else:
                result = await bound(*args, **call_kwargs)
                if commit:
                    await session.commit()
            return result

        return wrapper

    return decorator


def with_db_lock[**P, R](
    fn: Callable[P, Awaitable[R]] | None = None,
    *,
    lock_attr: str = "db_execution_lock",
) -> Any:
    """Serialize work on ``info.context.db_execution_lock``.

    Use around mutation members that call the optimizer after writes::

        @with_db_lock
        async def mutate(self, info: Info, ...):
            ...
            return await mutation_node(info, PostType, id)
    """

    def decorator(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            info = _find_info(*args, **kwargs)
            if info is None:
                raise TypeError("@with_db_lock requires an Info argument")
            lock = getattr(info.context, lock_attr)
            async with lock:
                return await func(*args, **kwargs)

        return wrapper

    if fn is not None:
        return decorator(fn)
    return decorator


def after_write_resolve(
    node_type: type[Any],
    *,
    id_attr: str = "id",
    field: str | None = None,
) -> Callable[[Callable[P, Awaitable[Any]]], Callable[P, Awaitable[Any]]]:
    """After a successful write, materialize the GraphQL node via the optimizer.

    The wrapped function must return an object with ``id`` (or ``id_attr``).
    ``info`` must be present as a kwarg or positional ``Info``::

        @after_write_resolve(PostType)
        async def create(...):
            return await repo.create(schema)
    """

    def decorator(fn: Callable[P, Awaitable[Any]]) -> Callable[P, Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
            info = _find_info(*args, **kwargs)
            if info is None:
                raise TypeError("@after_write_resolve requires Info")

            written = await fn(*args, **kwargs)
            node_id = getattr(written, id_attr)
            lock = getattr(info.context, "db_execution_lock", None)
            if lock is not None:
                async with lock:
                    resolved = await resolve_mutation_node(info, node_type, node_id, field=field)
            else:
                resolved = await resolve_mutation_node(info, node_type, node_id, field=field)
            if resolved is None:
                raise LookupError(f"Failed to resolve {node_type.__name__} after write: {node_id}")
            return resolved

        return wrapper

    return decorator

"""Map ``Result`` / ``DomainError`` into GraphQL unions and error extensions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any, Union, cast

import strawberry
from graphql import GraphQLError
from strawberry.scalars import JSON  # noqa: TC002

from strawberry_alchemy.architecture.results import DomainError, Err, Ok

if TYPE_CHECKING:
    from collections.abc import Callable

    from strawberry_alchemy.architecture.results import Result

__all__ = (
    "DomainErrorGQL",
    "domain_error_type",
    "graphql_error_from_domain",
    "map_result",
    "mutation_union",
    "raise_result",
)


@strawberry.type(name="DomainError")
class DomainErrorGQL:
    """Schema-facing representation of ``DomainError`` for mutation unions."""

    code: str
    message: str
    details: JSON = strawberry.field(default_factory=dict)


def domain_error_type(err: DomainError) -> DomainErrorGQL:
    """Convert a ``DomainError`` into the GraphQL type."""
    return DomainErrorGQL(
        code=err.code,
        message=err.message,
        details=cast("JSON", dict(err.details)),
    )


def mutation_union(*members: type[Any], name: str) -> Any:
    """Build a named Strawberry union for mutation success / error payloads.

    Example::

        CreatePostResult = mutation_union(PostType, DomainErrorGQL, name="CreatePostResult")
    """
    if len(members) < 2:
        raise ValueError("mutation_union() requires at least two member types")
    return Annotated[Union[members], strawberry.union(name)]  # noqa: UP007


def map_result[T](
    result: Result[T, DomainError] | Result[T, Any],
    *,
    ok: Callable[[T], Any],
    err: Callable[[DomainError], Any] | None = None,
) -> Any:
    """Map a ``Result`` to a GraphQL success or error payload.

    ``err`` defaults to ``domain_error_type``. Non-``DomainError`` failures are
    wrapped as ``DomainError(code="ERROR", message=str(error))``.
    """
    err_mapper = err or domain_error_type
    if isinstance(result, Ok):
        return ok(result.value)
    if isinstance(result, Err):
        error = result.error
        if isinstance(error, DomainError):
            return err_mapper(error)
        return err_mapper(DomainError("ERROR", str(error)))
    raise TypeError(f"map_result expected Ok/Err, got {type(result)!r}")


def graphql_error_from_domain(err: DomainError) -> GraphQLError:
    """Build a ``GraphQLError`` with ``extensions.code`` / ``details``."""
    return GraphQLError(
        message=err.message,
        extensions={"code": err.code, "details": dict(err.details)},
    )


def raise_result[T](result: Result[T, DomainError] | Result[T, Any]) -> T:
    """Unwrap ``Ok`` or raise a GraphQL error for ``Err``.

    Prefer ``map_result`` + mutation unions for expected domain failures; use
    this for unexpected / invariant errors that should appear in ``errors[]``.
    """
    if isinstance(result, Ok):
        return result.value
    if isinstance(result, Err):
        error = result.error
        if isinstance(error, DomainError):
            raise graphql_error_from_domain(error)
        raise graphql_error_from_domain(DomainError("ERROR", str(error)))
    raise TypeError(f"raise_result expected Ok/Err, got {type(result)!r}")

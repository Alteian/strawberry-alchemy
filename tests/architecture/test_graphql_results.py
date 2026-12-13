from __future__ import annotations

import pytest
import strawberry
from graphql import GraphQLError

from strawberry_alchemy import DomainError, err, ok
from strawberry_alchemy.graphql_results import (
    DomainErrorGQL,
    domain_error_type,
    graphql_error_from_domain,
    map_result,
    mutation_union,
    raise_result,
)


@strawberry.type(name="OkPayload")
class OkPayload:
    value: str


CreateResult = mutation_union(OkPayload, DomainErrorGQL, name="CreateResult")


@strawberry.type
class _Mutation:
    @strawberry.mutation
    def create(self, fail: bool = False) -> CreateResult:
        if fail:
            return map_result(
                err(DomainError("CONFLICT", "exists", {"field": "title"})),
                ok=lambda v: OkPayload(value=v),
            )
        return map_result(ok("hi"), ok=lambda v: OkPayload(value=v))


@strawberry.type
class _Query:
    @strawberry.field
    def ping(self) -> str:
        return "ok"


def test_domain_error_type_and_map_result() -> None:
    mapped = domain_error_type(DomainError("X", "msg", {"a": 1}))
    assert mapped.code == "X"
    assert mapped.message == "msg"
    assert mapped.details == {"a": 1}

    assert map_result(ok(1), ok=lambda v: v * 2) == 2
    failure = map_result(err(DomainError("E", "no")), ok=lambda v: v)
    assert isinstance(failure, DomainErrorGQL)
    assert failure.code == "E"

    wrapped = map_result(err("plain"), ok=lambda v: v)
    assert isinstance(wrapped, DomainErrorGQL)
    assert wrapped.code == "ERROR"


def test_mutation_union_requires_two_members() -> None:
    with pytest.raises(ValueError, match="at least two"):
        mutation_union(OkPayload, name="Bad")


def test_mutation_union_schema_ok_and_err() -> None:
    schema = strawberry.Schema(query=_Query, mutation=_Mutation)
    ok_result = schema.execute_sync("mutation { create { ... on OkPayload { value } } }")
    assert ok_result.errors is None
    assert ok_result.data == {"create": {"value": "hi"}}

    err_result = schema.execute_sync(
        "mutation { create(fail: true) { ... on DomainError { code message details } } }"
    )
    assert err_result.errors is None
    assert err_result.data == {
        "create": {"code": "CONFLICT", "message": "exists", "details": {"field": "title"}}
    }


def test_raise_result_and_graphql_error() -> None:
    assert raise_result(ok(42)) == 42
    gql_err = graphql_error_from_domain(DomainError("N", "nope", {"k": True}))
    assert isinstance(gql_err, GraphQLError)
    assert gql_err.extensions == {"code": "N", "details": {"k": True}}

    with pytest.raises(GraphQLError) as exc:
        raise_result(err(DomainError("FAIL", "boom")))
    assert exc.value.extensions == {"code": "FAIL", "details": {}}

    with pytest.raises(TypeError):
        map_result("not-a-result", ok=lambda v: v)  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        raise_result("not-a-result")  # type: ignore[arg-type]

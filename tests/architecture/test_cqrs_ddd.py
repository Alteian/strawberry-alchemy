from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

import pytest
from pydantic import BaseModel

from strawberry_alchemy import (
    AggregateRoot,
    DomainError,
    DomainEvent,
    Err,
    MessageBus,
    MutationOutcome,
    Ok,
    command_handler,
    err,
    get_command_bus,
    ok,
    query_handler,
    reset_command_bus,
)


@dataclass
class CreateThing:
    title: str


@dataclass
class GetThing:
    thing_id: str


@pytest.fixture(autouse=True)
def _reset_bus() -> None:
    reset_command_bus()
    yield
    reset_command_bus()


@pytest.mark.asyncio
async def test_command_and_query_bus() -> None:
    store: dict[str, str] = {}

    @command_handler(CreateThing)
    async def handle_create(cmd: CreateThing) -> str:
        thing_id = str(uuid4())
        store[thing_id] = cmd.title
        return thing_id

    @query_handler(GetThing)
    async def handle_get(q: GetThing) -> str | None:
        return store.get(q.thing_id)

    bus = get_command_bus()
    thing_id = await bus.execute(CreateThing(title="hello"))
    assert await bus.ask(GetThing(thing_id=thing_id)) == "hello"

    result = await bus.execute_result(CreateThing(title="x"))
    assert isinstance(result, Ok)


@pytest.mark.asyncio
async def test_bus_missing_handler() -> None:
    bus = MessageBus()

    @dataclass
    class Unknown:
        pass

    with pytest.raises(KeyError, match="No command handler"):
        await bus.execute(Unknown())


def test_aggregate_events_and_results() -> None:
    agg = AggregateRoot(id=uuid4())
    agg.record(DomainEvent("Created", aggregate_id=agg.id, payload={"x": 1}))
    assert len(agg.pending_events) == 1
    events = agg.pull_events()
    assert events[0].event_name == "Created"
    assert agg.pending_events == ()

    assert ok(1).unwrap() == 1
    assert err(DomainError("X", "nope")).unwrap_err().code == "X"
    with pytest.raises(ValueError):
        Err("boom").unwrap()

    outcome = MutationOutcome(payload={"id": 1}, events=(events[0],))
    assert outcome.payload["id"] == 1


def test_pydantic_command_shape() -> None:
    class CreatePostCommand(BaseModel):
        title: str
        actor_user_id: str | None = None

    cmd = CreatePostCommand(title="t", actor_user_id="u")
    assert cmd.title == "t"

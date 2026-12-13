from __future__ import annotations

import pytest

from strawberry_alchemy import (
    IdempotencyConflict,
    IdempotencyGuard,
    InMemoryIdempotencyStore,
    idempotent,
)


@pytest.mark.asyncio
async def test_idempotency_guard_caches() -> None:
    store = InMemoryIdempotencyStore()
    guard = IdempotencyGuard(store)
    calls = {"n": 0}

    async def body() -> str:
        calls["n"] += 1
        return "ok"

    assert await guard.run("k1", body) == "ok"
    assert await guard.run("k1", body) == "ok"
    assert calls["n"] == 1
    assert await guard.run(None, body) == "ok"
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_idempotency_conflict_and_decorator() -> None:
    store = InMemoryIdempotencyStore()

    @idempotent(store)
    async def create(*, title: str, idempotency_key: str | None = None) -> str:
        return title

    assert await create(title="a", idempotency_key="x") == "a"
    assert await create(title="b", idempotency_key="x") == "a"

    await store.begin("y", fingerprint="a")
    with pytest.raises(IdempotencyConflict):
        await store.begin("y", fingerprint="a")

from __future__ import annotations

import pytest

from strawberry_alchemy import batch_create, batch_update


@pytest.mark.asyncio
async def test_batch_create_and_update() -> None:
    created: list[object] = []

    async def create_one(schema: dict) -> dict:
        item = {**schema, "id": len(created) + 1}
        created.append(item)
        return item

    async def update_one(schema: dict) -> dict:
        return {**schema, "updated": True}

    result = await batch_create(create_one, [{"title": "a"}, {"title": "b"}])
    assert [w["title"] for w in result.written] == ["a", "b"]
    assert result.nodes is None

    updated = await batch_update(update_one, result.written)
    assert all(item["updated"] for item in updated.written)

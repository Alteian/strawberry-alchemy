from __future__ import annotations

import pytest

from strawberry_alchemy import ProcessManager, Saga, SagaAborted, SagaContext, step


@pytest.mark.asyncio
async def test_saga_success_and_compensation() -> None:
    log: list[str] = []

    async def reserve(ctx: SagaContext) -> str:
        log.append("reserve")
        return "r1"

    async def release(ctx: SagaContext, exc: BaseException | None) -> None:
        log.append("release")

    async def charge(ctx: SagaContext) -> str:
        log.append("charge")
        raise RuntimeError("card declined")

    async def refund(ctx: SagaContext, exc: BaseException | None) -> None:
        log.append("refund")

    saga = Saga(
        steps=[
            step("reserve", reserve, compensate=release),
            step("charge", charge, compensate=refund),
        ]
    )
    with pytest.raises(SagaAborted):
        await saga.execute()
    assert log == ["reserve", "charge", "release"]

    async def ok_charge(ctx: SagaContext) -> str:
        log.append("charge-ok")
        return "c1"

    ok_saga = Saga(steps=[step("reserve", reserve), step("charge", ok_charge)])
    ctx = await ok_saga.execute()
    assert ctx.data["charge"] == "c1"

    pm = ProcessManager()
    pm.register("checkout", ok_saga)
    await pm.start("checkout")
    with pytest.raises(KeyError):
        pm.get("missing")

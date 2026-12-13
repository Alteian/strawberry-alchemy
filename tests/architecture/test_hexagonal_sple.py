from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from strawberry_alchemy import (
    ExtensionPoint,
    Feature,
    FeatureRegistry,
    UnitOfWork,
    feature_required,
    get_feature_registry,
    provide,
    reset_feature_registry,
    unit_of_work,
)


class _Base(DeclarativeBase):
    pass


@pytest.fixture(autouse=True)
def _reset_features() -> None:
    reset_feature_registry()
    yield
    reset_feature_registry()


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(_Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        yield db
    await engine.dispose()


@pytest.mark.asyncio
async def test_unit_of_work_commits(session: AsyncSession) -> None:
    async with UnitOfWork(session) as uow:
        assert uow.session is session
    # exited without error → commit path exercised


@pytest.mark.asyncio
async def test_unit_of_work_helper(session: AsyncSession) -> None:
    async with unit_of_work(session) as uow:
        await uow.flush()


def test_feature_registry_and_extension_point() -> None:
    reg = FeatureRegistry()
    reg.register(Feature("billing", default_enabled=False))
    assert reg.is_enabled("billing") is False
    reg.enable("billing")
    assert reg.is_enabled("billing") is True

    point = ExtensionPoint("payment_gateway")
    point.bind("stripe", registry=reg)
    assert point.resolve(registry=reg) == "stripe"

    with pytest.raises(KeyError):
        reg.enable("missing")


@pytest.mark.asyncio
async def test_feature_required_decorator() -> None:
    reg = get_feature_registry()
    reg.register(Feature("comments", default_enabled=False))

    @feature_required("comments")
    async def list_comments() -> list[str]:
        return ["a"]

    with pytest.raises(PermissionError, match="disabled"):
        await list_comments()

    reg.enable("comments")
    assert await list_comments() == ["a"]


def test_provide_marks_factory() -> None:
    @provide
    def make_repo() -> str:
        return "repo"

    assert make_repo.__alchemy_provider__ is True  # type: ignore[attr-defined]
    assert make_repo() == "repo"

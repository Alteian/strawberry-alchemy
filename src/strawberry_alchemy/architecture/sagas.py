"""Lightweight saga / process-manager helpers (in-process, compensating steps)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

__all__ = (
    "Compensation",
    "ProcessManager",
    "Saga",
    "SagaAborted",
    "SagaContext",
    "SagaStep",
    "step",
)


class SagaAborted(RuntimeError):  # noqa: N818
    """Raised when a saga stops after a failed step (compensations already attempted)."""


@dataclass
class SagaContext:
    """Mutable bag shared across saga steps."""

    data: dict[str, Any] = field(default_factory=dict)
    results: list[Any] = field(default_factory=list)


class SagaStep(Protocol):
    name: str

    async def run(self, ctx: SagaContext) -> Any: ...

    async def compensate(self, ctx: SagaContext, error: BaseException | None = None) -> None: ...


@dataclass(slots=True)
class Compensation:
    """Named forward action + optional compensate callback."""

    name: str
    action: Callable[[SagaContext], Awaitable[Any]]
    undo: Callable[[SagaContext, BaseException | None], Awaitable[None]] | None = None

    async def run(self, ctx: SagaContext) -> Any:
        return await self.action(ctx)

    async def compensate(self, ctx: SagaContext, error: BaseException | None = None) -> None:
        if self.undo is not None:
            await self.undo(ctx, error)


def step(
    name: str,
    action: Callable[[SagaContext], Awaitable[Any]],
    *,
    compensate: Callable[[SagaContext, BaseException | None], Awaitable[None]] | None = None,
) -> Compensation:
    """Build a saga step from callables."""
    return Compensation(name=name, action=action, undo=compensate)


@dataclass
class Saga:
    """Execute steps in order; on failure, compensate completed steps in reverse.

    This is a thin orchestration helper — not a durable workflow engine::

        saga = Saga(steps=[
            step("reserve", reserve, compensate=release),
            step("charge", charge, compensate=refund),
        ])
        ctx = await saga.execute()
    """

    steps: Sequence[SagaStep]
    name: str = "saga"

    async def execute(self, ctx: SagaContext | None = None) -> SagaContext:
        context = ctx or SagaContext()
        completed: list[SagaStep] = []
        try:
            for saga_step in self.steps:
                result = await saga_step.run(context)
                context.results.append(result)
                context.data[saga_step.name] = result
                completed.append(saga_step)
        except BaseException as exc:
            for done in reversed(completed):
                try:
                    await done.compensate(context, exc)
                except Exception:
                    # Best-effort compensations; keep unwinding.
                    continue
            raise SagaAborted(f"{self.name} aborted at step after {len(completed)} success(es)") from exc
        return context


@dataclass
class ProcessManager:
    """Named registry of sagas (product/process vocabulary for SPLE-style apps)."""

    _sagas: dict[str, Saga] = field(default_factory=dict)

    def register(self, name: str, saga: Saga) -> None:
        self._sagas[name] = saga

    def get(self, name: str) -> Saga:
        try:
            return self._sagas[name]
        except KeyError as exc:
            raise KeyError(f"Unknown process/saga: {name!r}") from exc

    async def start(self, name: str, ctx: SagaContext | None = None) -> SagaContext:
        return await self.get(name).execute(ctx)

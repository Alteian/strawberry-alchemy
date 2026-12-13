"""Idempotency-key helpers for GraphQL mutations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable

__all__ = (
    "IdempotencyConflict",
    "IdempotencyGuard",
    "IdempotencyStore",
    "InMemoryIdempotencyStore",
    "idempotent",
)


class IdempotencyConflict(RuntimeError):  # noqa: N818
    """Raised when a key is already in-flight or completed with a different fingerprint."""


@runtime_checkable
class IdempotencyStore(Protocol):
    """Persist completed mutation results keyed by idempotency key."""

    async def get(self, key: str) -> Any | None: ...

    async def put(self, key: str, value: Any, *, fingerprint: Hashable | None = None) -> None: ...

    async def begin(self, key: str, *, fingerprint: Hashable | None = None) -> bool:
        """Mark ``key`` in-flight. Return False if already reserved/completed."""
        ...

    async def abort(self, key: str) -> None:
        """Release an in-flight reservation after failure."""
        ...


@dataclass
class InMemoryIdempotencyStore:
    """Process-local store (tests / single-worker). Not for multi-instance production."""

    _done: dict[str, tuple[Hashable | None, Any]] = field(default_factory=dict)
    _inflight: dict[str, Hashable | None] = field(default_factory=dict)

    async def get(self, key: str) -> Any | None:
        entry = self._done.get(key)
        return None if entry is None else entry[1]

    async def put(self, key: str, value: Any, *, fingerprint: Hashable | None = None) -> None:
        self._done[key] = (fingerprint, value)
        self._inflight.pop(key, None)

    async def begin(self, key: str, *, fingerprint: Hashable | None = None) -> bool:
        if key in self._done:
            stored_fp, _ = self._done[key]
            if fingerprint is not None and stored_fp is not None and fingerprint != stored_fp:
                raise IdempotencyConflict(f"Idempotency key {key!r} reused with different payload")
            return False
        if key in self._inflight:
            raise IdempotencyConflict(f"Idempotency key {key!r} already in flight")
        self._inflight[key] = fingerprint
        return True

    async def abort(self, key: str) -> None:
        self._inflight.pop(key, None)


@dataclass
class IdempotencyGuard:
    """Run an async mutation body at most once per key."""

    store: IdempotencyStore

    async def run(
        self,
        key: str | None,
        fn: Callable[[], Awaitable[Any]],
        *,
        fingerprint: Hashable | None = None,
    ) -> Any:
        if not key:
            return await fn()

        started = await self.store.begin(key, fingerprint=fingerprint)
        if not started:
            cached = await self.store.get(key)
            if cached is not None:
                return cached
            raise IdempotencyConflict(f"Idempotency key {key!r} has no cached result")

        try:
            result = await fn()
        except BaseException:
            await self.store.abort(key)
            raise
        await self.store.put(key, result, fingerprint=fingerprint)
        return result


def idempotent(
    store: IdempotencyStore,
    *,
    key_arg: str = "idempotency_key",
    fingerprint_arg: str | None = None,
) -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
    """Decorator: skip re-execution when ``idempotency_key`` was already seen.

    Expects the wrapped callable to accept ``idempotency_key: str | None = None``
    (or rename via ``key_arg``).
    """
    import functools

    guard = IdempotencyGuard(store)

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            key = kwargs.get(key_arg)
            fingerprint = kwargs.get(fingerprint_arg) if fingerprint_arg else None

            async def body() -> Any:
                return await fn(*args, **kwargs)

            return await guard.run(key, body, fingerprint=fingerprint)

        return wrapper

    return decorator

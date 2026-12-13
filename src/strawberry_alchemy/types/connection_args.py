"""Validate and normalize Relay connection pagination arguments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = ("ConnectionArgs", "ConnectionArgsError", "normalize_connection_args")


class ConnectionArgsError(ValueError):
    """Invalid combination of Relay connection arguments."""


@dataclass(frozen=True, slots=True)
class ConnectionArgs:
    """Normalized ``after`` / ``before`` / ``first`` / ``last`` for connections."""

    after: str | None = None
    before: str | None = None
    first: int | None = None
    last: int | None = None

    def as_kwargs(self) -> dict[str, Any]:
        return {
            "after": self.after,
            "before": self.before,
            "first": self.first,
            "last": self.last,
        }


def normalize_connection_args(
    *,
    after: str | None = None,
    before: str | None = None,
    first: int | None = None,
    last: int | None = None,
    max_results: int | None = None,
    allow_both_cursors: bool = True,
) -> ConnectionArgs:
    """Validate Relay connection args and optionally clamp page size.

    Raises ``ConnectionArgsError`` when ``first`` and ``last`` are both set, or
    when a page size is negative. When ``max_results`` is set, ``first`` /
    ``last`` are clamped to that ceiling (``None`` stays ``None``).
    """
    if first is not None and last is not None:
        raise ConnectionArgsError("Cannot provide both first and last")
    if first is not None and first < 0:
        raise ConnectionArgsError("first must be >= 0")
    if last is not None and last < 0:
        raise ConnectionArgsError("last must be >= 0")
    if not allow_both_cursors and after is not None and before is not None:
        raise ConnectionArgsError("Cannot provide both after and before")

    clamped_first = first
    clamped_last = last
    if max_results is not None:
        if max_results < 0:
            raise ConnectionArgsError("max_results must be >= 0")
        if clamped_first is not None:
            clamped_first = min(clamped_first, max_results)
        if clamped_last is not None:
            clamped_last = min(clamped_last, max_results)

    return ConnectionArgs(
        after=after,
        before=before,
        first=clamped_first,
        last=clamped_last,
    )

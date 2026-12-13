"""Small dependency-injection container for Hexagonal / application services."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeVar, cast, get_args, get_origin, get_type_hints

if TYPE_CHECKING:
    from collections.abc import Callable

T = TypeVar("T")

__all__ = (
    "Container",
    "ResolutionError",
    "inject",
    "reset_container",
    "get_container",
)


class ResolutionError(RuntimeError):
    """Raised when the container cannot resolve a dependency."""


@dataclass
class Container:
    """Explicit factory registry — not a full IoC framework.

    Register providers by type (or string key), then ``resolve`` / ``call``::

        c = Container()
        c.register(AsyncSession, lambda: session)
        c.register(PostRepository, lambda: PostRepository(c.resolve(AsyncSession)))
        repo = c.resolve(PostRepository)
    """

    _factories: dict[Any, Callable[[], Any]] = field(default_factory=dict)
    _singletons: dict[Any, Any] = field(default_factory=dict)
    _singleton_flags: set[Any] = field(default_factory=set)

    def register(
        self,
        key: Any,
        factory: Callable[[], Any],
        *,
        singleton: bool = True,
    ) -> None:
        self._factories[key] = factory
        if singleton:
            self._singleton_flags.add(key)
        else:
            self._singleton_flags.discard(key)
            self._singletons.pop(key, None)

    def register_instance(self, key: Any, instance: Any) -> None:
        self._singletons[key] = instance
        self._singleton_flags.add(key)
        self._factories[key] = lambda: instance

    def has(self, key: Any) -> bool:
        return key in self._factories or key in self._singletons

    def resolve(self, key: Any) -> Any:
        if key in self._singletons and key in self._singleton_flags:
            return self._singletons[key]
        if key not in self._factories:
            raise ResolutionError(f"No provider registered for {key!r}")
        value = self._factories[key]()
        if key in self._singleton_flags:
            self._singletons[key] = value
        return value

    def call(self, fn: Callable[..., T], **overrides: Any) -> T:
        """Call ``fn``, injecting parameters from the container by annotation."""
        hints = get_type_hints(fn)
        sig = inspect.signature(fn)
        kwargs: dict[str, Any] = dict(overrides)
        for name, param in sig.parameters.items():
            if name in kwargs:
                continue
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            annotation = hints.get(name, param.annotation)
            if annotation is inspect.Parameter.empty:
                if param.default is not inspect.Parameter.empty:
                    continue
                raise ResolutionError(f"Cannot inject {name!r}: missing annotation")
            key = _unwrap_annotation(annotation)
            if self.has(key):
                kwargs[name] = self.resolve(key)
            elif param.default is inspect.Parameter.empty:
                raise ResolutionError(f"Cannot inject {name!r}: no provider for {key!r}")
        return fn(**kwargs)

    def clear(self) -> None:
        self._factories.clear()
        self._singletons.clear()
        self._singleton_flags.clear()


def _unwrap_annotation(annotation: Any) -> Any:
    origin = get_origin(annotation)
    if origin is None:
        return annotation
    args = get_args(annotation)
    # Prefer the first concrete type for Optional/Union-style hints
    for arg in args:
        if arg is not type(None):
            return arg
    return annotation


_default_container = Container()


def get_container() -> Container:
    return _default_container


def reset_container() -> None:
    _default_container.clear()


def inject[T](fn: Callable[..., T] | None = None, *, container: Container | None = None) -> Any:
    """Decorator / wrapper that resolves ``fn`` via ``Container.call``."""

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        def wrapper(**kwargs: Any) -> T:
            c = container or get_container()
            return c.call(func, **kwargs)

        wrapper.__alchemy_inject__ = True  # type: ignore[attr-defined]
        wrapper.__wrapped__ = func  # type: ignore[attr-defined]
        return cast("Callable[..., T]", wrapper)

    if fn is not None:
        return decorator(fn)
    return decorator

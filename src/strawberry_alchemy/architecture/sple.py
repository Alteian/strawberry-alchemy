"""Software Product Line Engineering (SPLE) variability helpers."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])


@dataclass(frozen=True, slots=True)
class Feature:
    """Named product feature that can be toggled per deployment / tenant."""

    name: str
    description: str = ""
    default_enabled: bool = False


@dataclass
class FeatureRegistry:
    """In-process feature flag registry for SPLE product variants.

    Bind features at startup, then gate handlers / GraphQL fields::

        features = FeatureRegistry()
        features.register(Feature("comments", default_enabled=True))
        features.enable("comments")

        if features.is_enabled("comments"):
            ...
    """

    _features: dict[str, Feature] = field(default_factory=dict)
    _enabled: set[str] = field(default_factory=set)
    _bindings: dict[str, Any] = field(default_factory=dict)

    def register(self, feature: Feature) -> None:
        self._features[feature.name] = feature
        if feature.default_enabled:
            self._enabled.add(feature.name)

    def enable(self, name: str) -> None:
        if name not in self._features:
            raise KeyError(f"Unknown feature: {name}")
        self._enabled.add(name)

    def disable(self, name: str) -> None:
        self._enabled.discard(name)

    def is_enabled(self, name: str) -> bool:
        return name in self._enabled

    def require(self, name: str) -> None:
        if not self.is_enabled(name):
            raise PermissionError(f"Feature disabled: {name}")

    def bind(self, name: str, value: Any) -> None:
        """Bind a variant implementation for an extension point."""
        self._bindings[name] = value

    def resolve(self, name: str, default: Any = None) -> Any:
        return self._bindings.get(name, default)

    def features(self) -> Mapping[str, Feature]:
        return dict(self._features)

    def enabled_names(self) -> frozenset[str]:
        return frozenset(self._enabled)


_DEFAULT_FEATURES = FeatureRegistry()


def get_feature_registry() -> FeatureRegistry:
    return _DEFAULT_FEATURES


def reset_feature_registry() -> None:
    _DEFAULT_FEATURES._features.clear()
    _DEFAULT_FEATURES._enabled.clear()
    _DEFAULT_FEATURES._bindings.clear()


def feature_required(name: str, registry: FeatureRegistry | None = None) -> Callable[[F], F]:
    """Decorator that refuses to run when a feature flag is off."""

    def decorator(fn: F) -> F:
        import asyncio
        import functools

        if asyncio.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                reg = registry or get_feature_registry()
                reg.require(name)
                return await fn(*args, **kwargs)

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            reg = registry or get_feature_registry()
            reg.require(name)
            return fn(*args, **kwargs)

        return sync_wrapper  # type: ignore[return-value]

    return decorator


@dataclass(frozen=True, slots=True)
class ExtensionPoint:
    """Named variation point where product lines plug alternate adapters."""

    name: str
    description: str = ""

    def bind(self, value: Any, registry: FeatureRegistry | None = None) -> None:
        (registry or get_feature_registry()).bind(self.name, value)

    def resolve(self, default: Any = None, registry: FeatureRegistry | None = None) -> Any:
        return (registry or get_feature_registry()).resolve(self.name, default)

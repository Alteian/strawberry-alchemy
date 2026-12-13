from __future__ import annotations

import pytest

from strawberry_alchemy import Container, ResolutionError, get_container, inject, reset_container


def test_container_resolve_and_inject() -> None:
    reset_container()
    c = Container()
    c.register(str, lambda: "hello")
    c.register_instance(int, 7)

    def build(name: str, count: int) -> str:
        return f"{name}:{count}"

    assert c.call(build) == "hello:7"
    assert c.resolve(str) == "hello"

    get_container().register(str, lambda: "world")

    @inject
    def greet(name: str) -> str:
        return name.upper()

    assert greet() == "WORLD"
    reset_container()

    with pytest.raises(ResolutionError):
        c.resolve(bytes)

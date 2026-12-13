from __future__ import annotations

import strawberry

from strawberry_alchemy import Ordering, StringFilter, filter_input, order_input


def test_filter_input_injects_and_or() -> None:
    @filter_input
    class SampleFilter:
        title: StringFilter | None = strawberry.UNSET

    assert "AND" in SampleFilter.__annotations__
    assert "OR" in SampleFilter.__annotations__
    nested = SampleFilter(title=StringFilter(exact="x"))
    tree = SampleFilter(AND=[nested], OR=[nested])
    assert tree.AND is not None and len(tree.AND) == 1
    assert tree.OR is not None and len(tree.OR) == 1


def test_order_input_builds_ordering_fields() -> None:
    sample_order = order_input("title", "created_at", name="SampleOrder")
    assert sample_order.__name__ == "SampleOrder"
    inst = sample_order(title=Ordering.ASC, created_at=Ordering.DESC)
    assert inst.title == Ordering.ASC
    assert inst.created_at == Ordering.DESC


def test_order_input_requires_fields() -> None:
    import pytest

    with pytest.raises(ValueError, match="at least one"):
        order_input()

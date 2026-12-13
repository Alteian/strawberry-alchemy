from __future__ import annotations

import pytest

from strawberry_alchemy import ConnectionArgsError, normalize_connection_args


def test_normalize_clamps_and_rejects_both() -> None:
    args = normalize_connection_args(first=50, max_results=10)
    assert args.first == 10
    assert args.as_kwargs()["first"] == 10

    with pytest.raises(ConnectionArgsError, match="both first and last"):
        normalize_connection_args(first=1, last=1)

    with pytest.raises(ConnectionArgsError, match="first must"):
        normalize_connection_args(first=-1)

    with pytest.raises(ConnectionArgsError, match="after and before"):
        normalize_connection_args(after="a", before="b", allow_both_cursors=False)

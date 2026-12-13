from __future__ import annotations

from strawberry_alchemy.cli import main, render_filter_module
from tests.filtering.test_codegen import Article


def test_render_and_cli_writes_file(tmp_path) -> None:  # noqa: ANN001
    text = render_filter_module(Article, exclude=["blob"], include_relationships=False)
    assert "ArticleFilter" in text
    assert "StringFilter" in text
    assert "order_input" in text

    out = tmp_path / "generated_filters.py"
    code = main(
        [
            "codegen-filters",
            "tests.filtering.test_codegen:Article",
            "-o",
            str(out),
            "--exclude",
            "blob",
        ]
    )
    assert code == 0
    assert out.exists()
    assert "class ArticleFilter" in out.read_text()

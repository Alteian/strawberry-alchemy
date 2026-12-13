from __future__ import annotations

from strawberry_alchemy import filter_from_model, order_from_model

from .models import Post

PostFilter = filter_from_model(
    Post,
    exclude={"deleted_at"},
    extra={"title_search": str | None},
)

PostOrder = order_from_model(
    Post,
    include={"title", "created_at", "updated_at"},
    name="PostOrder",
)

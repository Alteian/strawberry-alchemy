from __future__ import annotations

import strawberry

from strawberry_alchemy import StringFilter, filter_input, order_input
from strawberry_alchemy.filtering import IDFilter


@filter_input
class PostFilter:
    title: StringFilter | None = strawberry.UNSET
    body: StringFilter | None = strawberry.UNSET
    user_id: IDFilter | None = strawberry.UNSET
    title_search: str | None = strawberry.UNSET


PostOrder = order_input("title", "created_at", "updated_at", name="PostOrder")

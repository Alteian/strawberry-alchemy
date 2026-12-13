from __future__ import annotations

import strawberry

from strawberry_alchemy import connection_field, list_field, node_field

from .filters import PostFilter, PostOrder
from .types import PostType


@strawberry.type
class PostQueries:
    node = node_field(PostType)
    list = list_field(PostType, filters=PostFilter, order=PostOrder)
    connection = connection_field(PostType, filters=PostFilter, order=PostOrder)


@strawberry.type
class Query:
    @strawberry.field
    def posts(self) -> PostQueries:
        return PostQueries()

from __future__ import annotations

import strawberry

from .mutations import Mutation
from .queries import Query

# Optional analytics (0.11+): register a factory, not a pre-built instance.
# from strawberry_alchemy import AlchemyAnalyticsExtension, LoggingConnector, configure_analytics
# configure_analytics(connectors=[LoggingConnector()])
# schema = strawberry.Schema(
#     query=Query,
#     mutation=Mutation,
#     extensions=[lambda: AlchemyAnalyticsExtension(include_in_response=False)],
# )

schema = strawberry.Schema(query=Query, mutation=Mutation)

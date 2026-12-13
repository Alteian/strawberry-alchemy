"""Strawberry ``SchemaExtension`` hooks for strawberry-alchemy."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from strawberry.extensions import SchemaExtension

if TYPE_CHECKING:
    from collections.abc import Generator

from strawberry_alchemy.analytics.config import (
    AnalyticsSettings,
    get_analytics_settings,
    set_on_context,
)
from strawberry_alchemy.analytics.connectors import (
    AnalyticsConnector,
    CompositeConnector,
    LoggingConnector,
)

__all__ = ("AlchemyAnalyticsExtension",)


class AlchemyAnalyticsExtension(SchemaExtension):
    """Enable optimizer analytics for every GraphQL operation.

    Attach to your schema::

        import strawberry
        from strawberry_alchemy import AlchemyAnalyticsExtension, LoggingConnector

        schema = strawberry.Schema(
            query=Query,
            extensions=[
                # Factory so each request gets a fresh extension instance.
                lambda: AlchemyAnalyticsExtension(
                    connectors=[LoggingConnector()],
                    include_in_response=False,
                ),
            ],
        )

    Per-request ``AnalyticsSettings`` are stored on ``info.context`` so
    ``QueryOptimizer`` creates analyzers automatically. When
    ``include_in_response=True``, aggregated report summaries are added under
    ``extensions.alchemyAnalytics`` in the GraphQL response.
    """

    def __init__(
        self,
        *,
        enabled: bool = True,
        connectors: list[AnalyticsConnector] | None = None,
        log_sql: bool = True,
        log_level: int = 20,
        include_in_response: bool = False,
        use_global_config: bool = True,
    ) -> None:
        self._enabled = enabled
        self._connectors = connectors
        self._log_sql = log_sql
        self._log_level = log_level
        self._include_in_response = include_in_response
        self._use_global_config = use_global_config

    def _build_settings(self) -> AnalyticsSettings:
        global_settings = get_analytics_settings() if self._use_global_config else None

        if self._connectors is not None:
            if len(self._connectors) == 0:
                connector: AnalyticsConnector | None = None
            elif len(self._connectors) == 1:
                connector = self._connectors[0]
            else:
                connector = CompositeConnector(self._connectors)
        elif global_settings is not None and global_settings.connector is not None:
            connector = global_settings.connector
        else:
            connector = LoggingConnector(include_sql=self._log_sql, level=self._log_level)

        include = self._include_in_response or (
            global_settings.include_in_response if global_settings is not None else False
        )
        enabled = self._enabled and (True if global_settings is None else global_settings.enabled or self._enabled)

        return AnalyticsSettings(
            enabled=enabled,
            log_sql=self._log_sql if global_settings is None else global_settings.log_sql,
            log_level=self._log_level if global_settings is None else global_settings.log_level,
            include_in_response=include,
            collect_reports=include,
            connector=connector,
        )

    def on_operation(self) -> Generator[None]:
        context = self.execution_context.context
        settings = self._build_settings()
        if settings.enabled:
            set_on_context(context, settings)

        yield

        if not settings.enabled or not settings.include_in_response:
            return

        payload: dict[str, Any] = {
            "queryCount": sum(r.query_count for r in settings.reports),
            "totalDurationMs": round(sum(r.total_duration_ms for r in settings.reports), 2),
            "reports": [
                {
                    "model": r.model_name,
                    "durationMs": r.total_duration_ms,
                    "queryCount": r.query_count,
                    "resultCount": r.result_count,
                    "warnings": list(r.warnings),
                }
                for r in settings.reports
            ],
        }
        self.execution_context.extensions_results["alchemyAnalytics"] = payload

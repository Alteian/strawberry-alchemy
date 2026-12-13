"""Global analytics configuration for QueryOptimizer / SchemaExtension."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from strawberry_alchemy.optimizer.query_analyzer import QueryAnalyzer, QueryReport

from .connectors import AnalyticsConnector, CompositeConnector, LoggingConnector

__all__ = (
    "AnalyticsSettings",
    "CONTEXT_ANALYTICS_KEY",
    "clear_analytics",
    "configure_analytics",
    "get_analytics_settings",
    "resolve_analyzer_for_info",
)

CONTEXT_ANALYTICS_KEY = "alchemy_analytics"


@dataclass
class AnalyticsSettings:
    """Process-wide or per-request analytics settings."""

    enabled: bool = False
    log_sql: bool = True
    log_level: int = 20  # logging.INFO
    include_in_response: bool = False
    collect_reports: bool = False
    connector: AnalyticsConnector | None = None
    # Filled when ``collect_reports`` is True (typically per GraphQL operation).
    reports: list[QueryReport] = field(default_factory=list)

    def make_analyzer(self) -> QueryAnalyzer:
        connector = self.connector

        def _on_report(report: QueryReport) -> None:
            if self.collect_reports:
                self.reports.append(report)
            if connector is not None:
                connector.emit(report)

        return QueryAnalyzer(
            log_sql=self.log_sql,
            log_level=self.log_level,
            on_report=_on_report,
        )


_GLOBAL: AnalyticsSettings | None = None


def configure_analytics(
    *,
    enabled: bool = True,
    connectors: list[AnalyticsConnector] | None = None,
    log_sql: bool = True,
    log_level: int = 20,
    include_in_response: bool = False,
) -> AnalyticsSettings:
    """Enable analytics process-wide (also used when env flags are unset).

    Example::

        from strawberry_alchemy.analytics import (
            configure_analytics,
            LoggingConnector,
            OpenTelemetryConnector,
        )

        configure_analytics(
            connectors=[LoggingConnector(), OpenTelemetryConnector()],
        )
    """
    global _GLOBAL
    connector: AnalyticsConnector | None
    if not connectors:
        connector = LoggingConnector(include_sql=log_sql, level=log_level) if enabled else None
    elif len(connectors) == 1:
        connector = connectors[0]
    else:
        connector = CompositeConnector(connectors)

    _GLOBAL = AnalyticsSettings(
        enabled=enabled,
        log_sql=log_sql,
        log_level=log_level,
        include_in_response=include_in_response,
        connector=connector,
    )
    return _GLOBAL


def clear_analytics() -> None:
    """Reset process-wide analytics (tests / worker shutdown)."""
    global _GLOBAL
    _GLOBAL = None


def get_analytics_settings() -> AnalyticsSettings | None:
    return _GLOBAL


def _env_enabled() -> bool:
    for key in ("STRAWBERRY_ALCHEMY_ANALYTICS", "QUERY_ANALYZER_ENABLED"):
        raw = os.environ.get(key)
        if raw is None:
            continue
        return raw.strip().lower() not in {"", "0", "false", "no", "off"}
    return False


def _get_from_context(context: Any) -> AnalyticsSettings | None:
    if context is None:
        return None
    if isinstance(context, dict):
        value = context.get(CONTEXT_ANALYTICS_KEY)
        return value if isinstance(value, AnalyticsSettings) else None
    value = getattr(context, CONTEXT_ANALYTICS_KEY, None)
    return value if isinstance(value, AnalyticsSettings) else None


def set_on_context(context: Any, settings: AnalyticsSettings) -> None:
    if isinstance(context, dict):
        context[CONTEXT_ANALYTICS_KEY] = settings
        return
    setattr(context, CONTEXT_ANALYTICS_KEY, settings)


def resolve_analyzer_for_info(info: Any, *, explicit: QueryAnalyzer | None = None) -> QueryAnalyzer | None:
    """Pick an analyzer: explicit → context settings → global → env legacy."""
    if explicit is not None:
        return explicit

    context = getattr(info, "context", None)
    ctx_settings = _get_from_context(context)
    if ctx_settings is not None and ctx_settings.enabled:
        return ctx_settings.make_analyzer()

    global_settings = get_analytics_settings()
    if global_settings is not None and global_settings.enabled:
        return global_settings.make_analyzer()

    if _env_enabled():
        # Legacy QUERY_ANALYZER_ENABLED path — logging only, no connector.
        return QueryAnalyzer(log_sql=True, log_level=20)

    return None

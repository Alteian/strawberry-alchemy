"""Production analytics: connectors + configuration for QueryOptimizer reports."""

from .config import (
    CONTEXT_ANALYTICS_KEY,
    AnalyticsSettings,
    clear_analytics,
    configure_analytics,
    get_analytics_settings,
    resolve_analyzer_for_info,
    set_on_context,
)
from .connectors import (
    AnalyticsConnector,
    CallbackConnector,
    CompositeConnector,
    LoggingConnector,
    OpenTelemetryConnector,
)

__all__ = (
    "CONTEXT_ANALYTICS_KEY",
    "AnalyticsConnector",
    "AnalyticsSettings",
    "CallbackConnector",
    "CompositeConnector",
    "LoggingConnector",
    "OpenTelemetryConnector",
    "clear_analytics",
    "configure_analytics",
    "get_analytics_settings",
    "resolve_analyzer_for_info",
    "set_on_context",
)

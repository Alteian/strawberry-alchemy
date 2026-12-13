"""Pluggable analytics connectors that receive ``QueryReport`` instances."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from strawberry_alchemy.optimizer.query_analyzer import QueryReport

logger = logging.getLogger("strawberry_alchemy.analytics")

__all__ = (
    "AnalyticsConnector",
    "CallbackConnector",
    "CompositeConnector",
    "LoggingConnector",
    "OpenTelemetryConnector",
)


@runtime_checkable
class AnalyticsConnector(Protocol):
    """Sink for optimizer ``QueryReport`` payloads (metrics, OTel, logs, …)."""

    def emit(self, report: QueryReport) -> None: ...


class LoggingConnector:
    """Emit ``QueryReport.summary()`` (and optional SQL detail) to a logger."""

    def __init__(
        self,
        *,
        logger_name: str = "strawberry_alchemy.analytics",
        level: int = logging.INFO,
        include_sql: bool = False,
    ) -> None:
        self._logger = logging.getLogger(logger_name)
        self._level = level
        self._include_sql = include_sql

    def emit(self, report: QueryReport) -> None:
        self._logger.log(self._level, "alchemy analytics: %s", report.summary())
        if self._include_sql:
            for query in report.queries:
                self._logger.log(
                    self._level,
                    "  [%s] %s (%d rows, %.1fms)",
                    query.label,
                    query.sql,
                    query.row_count,
                    query.duration_ms,
                )


class CallbackConnector:
    """Forward each report to a user callback (sync)."""

    def __init__(self, callback: Callable[[QueryReport], None]) -> None:
        self._callback = callback

    def emit(self, report: QueryReport) -> None:
        self._callback(report)


class CompositeConnector:
    """Fan-out to multiple connectors; never lets one failure block the rest."""

    def __init__(self, connectors: Sequence[AnalyticsConnector]) -> None:
        self._connectors = list(connectors)

    def emit(self, report: QueryReport) -> None:
        for connector in self._connectors:
            try:
                connector.emit(report)
            except Exception:
                logger.exception("analytics connector %s failed", type(connector).__name__)


class OpenTelemetryConnector:
    """Record optimizer reports as OpenTelemetry span events / attributes.

    Requires the optional extra::

        pip install 'strawberry-alchemy[otel]'

    Uses only ``opentelemetry-api`` (no SDK import). No-ops with a warning if
    the API package is not installed.
    """

    def __init__(self, *, tracer_name: str = "strawberry_alchemy") -> None:
        self._tracer_name = tracer_name
        self._tracer: Any | None
        try:
            from opentelemetry import trace  # type: ignore[import-not-found]

            self._tracer = trace.get_tracer(tracer_name)
            self._available = True
        except ImportError:
            self._tracer = None
            self._available = False
            logger.warning(
                "OpenTelemetryConnector requires opentelemetry-api; "
                "install with: pip install 'strawberry-alchemy[otel]'"
            )

    def emit(self, report: QueryReport) -> None:
        if not self._available or self._tracer is None:
            return

        from opentelemetry import trace

        span = trace.get_current_span()
        if span is None or not span.is_recording():
            with self._tracer.start_as_current_span("strawberry_alchemy.optimize_query") as child:
                self._annotate(child, report)
            return

        self._annotate(span, report)

    @staticmethod
    def _annotate(span: Any, report: QueryReport) -> None:
        span.set_attribute("alchemy.model", report.model_name)
        span.set_attribute("alchemy.query_count", report.query_count)
        span.set_attribute("alchemy.result_count", report.result_count)
        span.set_attribute("alchemy.duration_ms", report.total_duration_ms)
        if report.total_count is not None:
            span.set_attribute("alchemy.total_count", report.total_count)
        span.set_attribute("alchemy.relationships", len(report.relationships_loaded))
        span.set_attribute("alchemy.deferred_fields", len(report.deferred_fields))
        if report.warnings:
            span.set_attribute("alchemy.warning_count", len(report.warnings))
        span.add_event(
            "alchemy.query_report",
            {
                "model": report.model_name,
                "summary": report.summary(),
            },
        )

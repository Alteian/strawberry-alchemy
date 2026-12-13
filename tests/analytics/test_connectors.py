from __future__ import annotations

from strawberry_alchemy.analytics import (
    CallbackConnector,
    CompositeConnector,
    LoggingConnector,
    OpenTelemetryConnector,
    clear_analytics,
    configure_analytics,
)
from strawberry_alchemy.optimizer.query_analyzer import QueryAnalyzer, QueryReport


def setup_function() -> None:
    clear_analytics()


def teardown_function() -> None:
    clear_analytics()


def test_callback_and_composite_connectors() -> None:
    seen: list[QueryReport] = []
    broken_calls = {"n": 0}

    class Broken:
        def emit(self, report: QueryReport) -> None:
            broken_calls["n"] += 1
            raise RuntimeError("boom")

    composite = CompositeConnector(
        [
            Broken(),  # type: ignore[list-item]
            CallbackConnector(seen.append),
            LoggingConnector(include_sql=False),
        ]
    )
    report = QueryReport(model_name="Post", query_count=1, result_count=2, total_duration_ms=1.5)
    composite.emit(report)
    assert broken_calls["n"] == 1
    assert len(seen) == 1
    assert seen[0].model_name == "Post"


def test_configure_analytics_wires_analyzer_on_report() -> None:
    seen: list[QueryReport] = []
    configure_analytics(connectors=[CallbackConnector(seen.append)], log_sql=False)
    analyzer = QueryAnalyzer(log_sql=False, on_report=None)
    # Resolve via settings.make_analyzer path
    from strawberry_alchemy.analytics import get_analytics_settings

    settings = get_analytics_settings()
    assert settings is not None
    analyzer = settings.make_analyzer()
    analyzer.begin(type("M", (), {}))
    analyzer.record_result(3, total_count=10)
    analyzer.end()
    analyzer.log_report()
    assert len(seen) == 1
    assert seen[0].result_count == 3


def test_otel_connector_noops_without_sdk_crash() -> None:
    # May or may not have opentelemetry-api installed; must not raise on emit.
    connector = OpenTelemetryConnector()
    connector.emit(QueryReport(model_name="X", query_count=0, result_count=0))

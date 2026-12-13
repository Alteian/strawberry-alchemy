from __future__ import annotations

import sys
import types
from typing import TYPE_CHECKING

from strawberry_alchemy.analytics import (
    CallbackConnector,
    CompositeConnector,
    LoggingConnector,
    OpenTelemetryConnector,
    clear_analytics,
    configure_analytics,
)
from strawberry_alchemy.optimizer.query_analyzer import QueryEvent, QueryReport

if TYPE_CHECKING:
    import pytest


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
    connector = OpenTelemetryConnector()
    connector.emit(QueryReport(model_name="X", query_count=0, result_count=0))


def _install_fake_otel(
    monkeypatch: pytest.MonkeyPatch,
    *,
    current_span: object | None,
    child_span: object | None = None,
) -> object:
    tracer = types.SimpleNamespace()

    def start_as_current_span(name: str) -> object:
        assert child_span is not None
        return child_span

    tracer.start_as_current_span = start_as_current_span

    trace_mod = types.ModuleType("opentelemetry.trace")
    trace_mod.get_tracer = lambda name: tracer  # type: ignore[attr-defined]
    trace_mod.get_current_span = lambda: current_span  # type: ignore[attr-defined]

    otel_pkg = types.ModuleType("opentelemetry")
    otel_pkg.trace = trace_mod  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "opentelemetry", otel_pkg)
    monkeypatch.setitem(sys.modules, "opentelemetry.trace", trace_mod)
    return tracer


def test_otel_connector_annotates_current_span(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Span:
        def __init__(self) -> None:
            self.attrs: dict[str, object] = {}
            self.events: list[tuple[str, dict[str, object]]] = []

        def is_recording(self) -> bool:
            return True

        def set_attribute(self, key: str, value: object) -> None:
            self.attrs[key] = value

        def add_event(self, name: str, attributes: dict[str, object] | None = None) -> None:
            self.events.append((name, attributes or {}))

    span = _Span()
    tracer = _install_fake_otel(monkeypatch, current_span=span)

    connector = OpenTelemetryConnector.__new__(OpenTelemetryConnector)
    connector._tracer_name = "test"  # noqa: SLF001
    connector._tracer = tracer  # noqa: SLF001
    connector._available = True  # noqa: SLF001

    report = QueryReport(
        model_name="Post",
        query_count=2,
        result_count=5,
        total_duration_ms=3.0,
        total_count=10,
        relationships_loaded=["comments"],
        deferred_fields=["secret"],
        warnings=["w"],
    )
    connector.emit(report)
    assert span.attrs["alchemy.model"] == "Post"
    assert span.attrs["alchemy.query_count"] == 2
    assert span.attrs["alchemy.total_count"] == 10
    assert span.attrs["alchemy.warning_count"] == 1
    assert span.events[0][0] == "alchemy.query_report"


def test_otel_connector_starts_child_when_no_recording_span(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Span:
        def __init__(self) -> None:
            self.attrs: dict[str, object] = {}
            self.events: list[tuple[str, dict[str, object]]] = []

        def is_recording(self) -> bool:
            return False

        def set_attribute(self, key: str, value: object) -> None:
            self.attrs[key] = value

        def add_event(self, name: str, attributes: dict[str, object] | None = None) -> None:
            self.events.append((name, attributes or {}))

        def __enter__(self) -> _Span:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    child = _Span()
    tracer = _install_fake_otel(monkeypatch, current_span=None, child_span=child)

    connector = OpenTelemetryConnector.__new__(OpenTelemetryConnector)
    connector._tracer_name = "test"  # noqa: SLF001
    connector._tracer = tracer  # noqa: SLF001
    connector._available = True  # noqa: SLF001
    connector.emit(QueryReport(model_name="X", query_count=1, result_count=1, total_duration_ms=1.0))
    assert child.attrs["alchemy.model"] == "X"


def test_logging_connector_include_sql() -> None:
    report = QueryReport(model_name="Post", query_count=1, result_count=1, total_duration_ms=1.0)
    report.queries.append(
        QueryEvent(label="main", sql="SELECT 1", row_count=1, duration_ms=0.5),
    )
    LoggingConnector(include_sql=True).emit(report)

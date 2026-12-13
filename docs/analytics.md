# Analytics and extensions

Production hooks for exporting optimizer `QueryReport` data to logs, metrics,
OpenTelemetry, or custom sinks — plus a Strawberry `SchemaExtension` that turns
them on per GraphQL operation.

## Quick start

```python
import strawberry
from strawberry_alchemy import (
    AlchemyAnalyticsExtension,
    LoggingConnector,
    OpenTelemetryConnector,
    configure_analytics,
)

# Optional: process-wide defaults (also used without the extension).
configure_analytics(
    connectors=[
        LoggingConnector(include_sql=False),
        OpenTelemetryConnector(),  # requires strawberry-alchemy[otel]
    ],
)

schema = strawberry.Schema(
    query=Query,
    extensions=[
        lambda: AlchemyAnalyticsExtension(include_in_response=False),
    ],
)
```

Enable without code via env (legacy-compatible):

```bash
export STRAWBERRY_ALCHEMY_ANALYTICS=1
# or
export QUERY_ANALYZER_ENABLED=1
```

## Connectors

| Connector | Role |
|---|---|
| `LoggingConnector` | Logger summary (+ optional SQL lines) |
| `CallbackConnector(fn)` | Sync callback with each `QueryReport` |
| `CompositeConnector([...])` | Fan-out; one failure does not stop the others |
| `OpenTelemetryConnector` | Span attributes / events (`pip install 'strawberry-alchemy[otel]'`) |

Implement `AnalyticsConnector` (`emit(report: QueryReport) -> None`) for Datadog,
Prometheus, Hexagon, etc.

```python
from strawberry_alchemy import CallbackConnector, configure_analytics

configure_analytics(
    connectors=[CallbackConnector(lambda r: metrics.histogram("alchemy.ms", r.total_duration_ms))],
)
```

## `AlchemyAnalyticsExtension`

Attaches per-request `AnalyticsSettings` to `info.context` so every
`QueryOptimizer` constructed during the operation records reports.

| Option | Default | Meaning |
|---|---|---|
| `enabled` | `True` | Master switch for this extension |
| `connectors` | logging (or global) | Sinks for this operation |
| `log_sql` | `True` | Include SQL text in analyzer |
| `include_in_response` | `False` | Add `extensions.alchemyAnalytics` |
| `use_global_config` | `True` | Merge with `configure_analytics()` |

When `include_in_response=True`, responses gain:

```json
{
  "extensions": {
    "alchemyAnalytics": {
      "queryCount": 2,
      "totalDurationMs": 4.2,
      "reports": [
        {"model": "Post", "durationMs": 4.2, "queryCount": 2, "resultCount": 10, "warnings": []}
      ]
    }
  }
}
```

Pass a **factory** (`lambda: AlchemyAnalyticsExtension(...)`) in
`extensions=[...]` so Strawberry constructs a fresh instance per request.

## How it wires into the optimizer

Resolution order for `QueryOptimizer(..., analyzer=)`:

1. Explicit `analyzer=` argument
2. Per-request settings on `info.context` (`alchemy_analytics`) from the extension
3. Process-wide `configure_analytics()`
4. Env `STRAWBERRY_ALCHEMY_ANALYTICS` / `QUERY_ANALYZER_ENABLED` (logging-only)

`QueryAnalyzer.on_report` still works for one-off custom analyzers.

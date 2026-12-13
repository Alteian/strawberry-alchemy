# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.15.0] — 2026-12-13

### Changed

- **Optimizer performance** — `resolve_list` runs `COUNT` only when `totalCount`
  is selected (or `return_total_count=True`); count SQL is a distinct-PK
  subquery rather than wrapping the full entity select; analyzer SQL compile
  runs only when `log_sql` is on; to-one relations use `joinedload`; nested
  collection order is applied on the load path without mutating
  `RelationshipProperty.order_by`; `Result.unique()` runs only when filter
  joins or SQL annotations can duplicate parent rows.

### Docs

- PyPI / project `Documentation` URL points at GitHub Pages.

## [0.14.0] — 2026-12-13

### Added

- **`FloatFilter` / `DecimalFilter`** — numeric operator inputs; codegen maps
  `Float` → `FloatFilter` and `Numeric` → `DecimalFilter`.
- **`filter_from_model(..., include_relationships=True)`** — optional dict stubs
  for relationship names.
- **CLI** — `strawberry-alchemy codegen-filters module:Model -o path.py`.
- **Idempotency** — `InMemoryIdempotencyStore`, `IdempotencyGuard`, `@idempotent`.
- **Batch mutations** — `batch_create` / `batch_update` / `resolve_written_nodes`.
- **Connection args** — `normalize_connection_args` / `ConnectionArgs`.
- **Sagas** — `Saga`, `step`, `ProcessManager` with compensating actions.
- **DI** — `Container`, `@inject`, `get_container` / `reset_container`.
- **Docs CI** — MkDocs GitHub Pages deploy workflow on version tags.

### Docs

- Architecture / filtering / API reference updates for the above.

## [0.13.0] — 2026-12-13

### Added

- **Filter / order codegen** — `filter_from_model` / `order_from_model` build
  Strawberry inputs from SQLAlchemy mapped columns (`extra=` for custom fields).
- **GraphQL Result mapping** — `DomainErrorGQL`, `mutation_union`, `map_result`,
  `domain_error_type`, `graphql_error_from_domain`, `raise_result`.
- **Atomicity / outbox** — `atomic`, `run_atomic`, `AtomicUnitOfWork`,
  `OutboxSink`, `CallbackOutbox` for same-transaction writes + domain events.

### Docs

- Filtering codegen; architecture atomicity + GraphQL Result sections; blog
  example uses codegen filters and `create_post_atomic`.

## [0.12.0] — 2026-12-13

### Added

- **Architecture package** — DDD (`AggregateRoot`, `DomainEvent`), CQRS
  (`MessageBus`, `@command_handler` / `@query_handler`), Hexagonal
  (`UnitOfWork`, `AdapterContext`, port markers), SPLE (`FeatureRegistry`,
  `ExtensionPoint`, `@feature_required`), and typed `Result` / `MutationOutcome`
  / `DomainError` helpers.
- **Decorators** — `@transactional`, `@with_db_lock`, `@after_write_resolve`.
- **Preparation** — `prepare_command`, `prepare_mutation`, `resolve_actor`,
  `PreparedMutation` for GraphQL → application-layer handoff.

### Changed

- PyPI classifier **Alpha → Beta** (`Development Status :: 4 - Beta`).

### Docs

- New [Architecture](docs/architecture.md) guide.

## [0.11.0] — 2026-12-13

### Added

- **Analytics connectors** — `LoggingConnector`, `CallbackConnector`,
  `CompositeConnector`, `OpenTelemetryConnector` (`pip install
  'strawberry-alchemy[otel]'`), plus `AnalyticsConnector` Protocol.
- **`configure_analytics` / `clear_analytics`** — process-wide analytics config
  consumed by `QueryOptimizer`.
- **`AlchemyAnalyticsExtension`** — Strawberry `SchemaExtension` that enables
  per-request analyzer wiring; optional `extensions.alchemyAnalytics` payload.
- Env **`STRAWBERRY_ALCHEMY_ANALYTICS`** (alongside legacy `QUERY_ANALYZER_ENABLED`).

### Docs

- New [Analytics and extensions](docs/analytics.md) guide; roadmap / API updates.

## [0.10.0] — 2026-12-13

### Added

- **`node_field` / `list_field` / `connection_field`** — Strawberry field factories
  that wire `BaseNodeType.resolve_*` (optional `filters=` / `order=` input types).
- **`mutation_node` / `mutation_nodes`** — aliases of `resolve_mutation_node(s)`
  next to the field factories.
- **`@filter_input`** — decorator that injects recursive `AND` / `OR` on filter
  inputs.
- **`order_input(*fields)`** — builds a Strawberry order input of `Ordering`
  fields for `QueryOptimizer.process_order`.
- **`AlchemyContext`** — public Protocol for the `info.context` contract
  (`get_session`, `db_execution_lock`).
- **`selection_requests_total_count`** — helper used by connections to detect
  `totalCount` in the selection set.

### Changed

- **`resolve_list`** — when `limit` is omitted / `None`, defaults to
  `info.schema.config.relay_max_results` (was unbounded).
- **`resolve_connection` / `SliceMetadata`** — when `first`/`last` are omitted,
  the page is capped to `relay_max_results` with a SQL `LIMIT` (was uncapped).
- **`OptimizedListConnection.total_count`** — computed from a COUNT when
  `totalCount` is selected (or `return_total_count=True`); no longer falls back
  to the page-buffer length. `return_total_count` default is now `None`
  (auto-detect) instead of `False`.
- Blog example uses field factories, `@filter_input` / `order_input`, and
  `mutation_node` for create/update payloads.

### Fixed

- **Connections** omitted SQL `LIMIT` when neither `first` nor `last` was passed.
- **`last` + `before`** trimmed the wrong window and mislabeled cursors.
- **`totalCount`** lied (page size / page size+1) unless `return_total_count=True`.
- **`resolve_nodes`** did not preserve input order or pad missing / ACL-hidden
  IDs with `None` (docs claimed DataLoader-safe behavior).

### Docs

- New Utility resolvers page; queries / filtering / getting-started / roadmap /
  API reference updates for 0.10.0.

## [0.9.1] — 2026-11-28

### Added

- **`BaseNodeType.resolve_node` / `resolve_nodes`** — `target_field_path=` (drill into
  nested mutation payload selections) and `acquire_lock=` (default `True`; set
  `False` when the caller already holds `db_execution_lock`).
- **`resolve_mutation_node` / `resolve_mutation_nodes`** — thin helpers that call
  resolve with `acquire_lock=False` and optional `field=` path for CQRS-style
  post-write payload materialization.

### Docs

- Permissions / mutations: returning optimized nodes from mutation resolvers.

## [0.9.0] — 2026-11-27

### Changed

- **Breaking** — rename `BaseNodeType` nested-cap ClassVar from `config` to
  `node_config` (no compatibility alias). The old name reserved a common
  domain field (`config` JSON / dict payloads). Migration: rename ClassVars
  and any `BaseNodeType.config = …` assignments to `node_config`.

### Docs

- Types guide: document `node_config` and that domain fields may be named
  `config`.

## [0.8.1] — 2026-11-27

### Changed

- Require **SQLAlchemy >= 2.1.9** and **strawberry-graphql >= 0.341.3**.
  SQLAlchemy 2.1.7–2.1.9 include fixes for `selectinload(...).and_()` criteria
  (parenthesization / cache correctness and edge-local filter scope) that the
  optimizer uses for nested ACL and `max_items` caps.

## [0.8.0] — 2026-11-27

### Added

- **`NodeConfig`** — frozen ClassVar on `BaseNodeType` (`config`) for nested
  to-many caps: `max_items` (default `100`) and per-field `fields={...}`.
  `None` = unlimited; non-positive values raise.
- **`MaxItems`** — `FieldExtension` for per-edge overrides (wins over
  `NodeConfig`). Mirrors `RelationAccessFilter` attachment style.
- **`NestedListResult[T]`** — `{items, has_more}` wrapper for nested to-many
  fields. Optimizer fetches `max_items + 1`; mapping trims and sets `has_more`.
- **`PrefetchRelated.max_items`** — optional cap on `@optimize_field` prefetches
  (`None` = unlimited; omit to inherit `NodeConfig` / `MaxItems`).
- Composite-PK to-many relationships are capped via multi-column `ROW_NUMBER`
  + `tuple_().in_()` (M2M / secondary tables still uncapped).

### Changed

- **Breaking** — nested to-many `selectinload`s are capped at 100 items per
  parent by default. Prefer `NestedListResult` so clients can read `hasMore`.
  Bare `list[T]` fields are still capped for safety but cannot surface
  `has_more`. Override with `NodeConfig(max_items=None)` / `MaxItems(None)` /
  `config.fields` / app-wide `BaseNodeType.config = NodeConfig(...)`.
- Resolution order: `PrefetchRelated.max_items` → `MaxItems` →
  `NodeConfig.fields[field]` → `NodeConfig.max_items` → `100`.

### Fixed

- Nested list caps apply ACL / prefetch filters **inside** the `ROW_NUMBER`
  window so `NestedListResult.has_more` reflects authorized rows, not a
  pre-ACL slice.

### Docs

- Clarify that Relay connections are capped via `relay_max_results` /
  `first` / `last`, not `NodeConfig` (pagination notes + types / optimizer).

## [0.7.3] — 2026-11-22

### Added

- **`DateFilter`** is re-exported from the top-level `strawberry_alchemy` package
  (alongside the other filter inputs).

### Changed

- **Docs** — full rewrite of MkDocs + README for 0.7.x APIs, including a new
  Recipes page for production wrapping patterns; CONTRIBUTING covers
  `make docs` / `make docs-serve`.

## [0.7.2] — 2026-11-21

### Added

- **`DateFilter`** — operator input for SQLAlchemy ``Date`` columns (`ge` / `lt`
  half-open ranges, ISO date strings). `FilterBuilder` parses `Date` columns
  separately from `DateTimeFilter`.

### Fixed

- **`FilterBuilder`** — boolean operator values (e.g. ``isnull: true``) are no
  longer coerced to the column type, so ``DateTimeFilter(isnull=True)`` works.

## [0.7.1] — 2026-11-21

### Added

- **`RelationAccessFilter(foreign_key=...)`** — optional FK fallback for mutation
  `to_type()` paths: when the relationship attribute is missing but the FK is set,
  load via `resolve_nodes` with the edge ACL (optimizer-prefetched values are
  returned as-is).

## [0.7.0] — 2026-11-21

### Added

- **`RelationAccessFilter`** — `FieldExtension` for per-relationship ACL override on
  nested `selectinload`. Use when the same related model needs a different
  `AccessControlFilter` on one GraphQL edge than on another (e.g. reporting-line
  manager vs people-scope employment). The override is edge-local and does **not**
  overwrite the model-keyed ACL registry.
- **`PrefetchRelated.access_filter`** — same edge-local ACL for `@optimize_field`
  prefetches; AND-ed with `filter` / `filter_current_user` conditions.

## [0.6.0] — 2026-11-12

### Added

- **`BaseSchema.from_input` / `schema_from_input`** — build a Pydantic/`BaseSchema`
  instance from a Strawberry GraphQL input. Same-named fields are copied;
  `relay.GlobalID` values become `uuid.UUID`; omitted (`UNSET`) fields keep the
  model defaults; explicit `None` is preserved; kwargs win. Works for plain
  `BaseModel` targets via `schema_from_input` (command schemas in adapters).

## [0.5.2] — 2026-11-12

### Fixed

- **`from_schema` / `to_type` convert nested schemas.** Nested Pydantic/`BaseSchema`
  values (and lists of them) on GraphQL object fields become the related Strawberry
  types, including `Annotated` / `strawberry.lazy` field types. Explicit kwargs still
  win, `exclude=` skips fields, JSON/`dict` scalars are left alone, and cyclic
  back-references resolve to `None` instead of recursing forever.

## [0.5.1] — 2026-11-09

### Changed

- Dropped the `python-dateutil` dependency. `DateTimeFilter` values are parsed with
  stdlib `datetime.fromisoformat` (Python `>= 3.13`). This removes the conflict with
  packages that still require `python-dateutil<3` (e.g. `hatchet-sdk`), so consumers
  no longer need a uv `override-dependencies` pin for dateutil 4.x.

## [0.5.0] — 2026-11-03

### Added

- **Nested relation ACL** — registered `AccessControlFilter` criteria apply on eager
  `selectinload` relations (not only the root query / `totalCount`).
- **JSONB key traversal + selection trim** — nested keys (e.g. `title.cs.icontains`)
  compile to `column['cs'].astext` filters; partial JSONB selections stay undeferred
  and trim output keys to the selection tree.
- **Postgres CI** — GitHub Actions Postgres 16 service job runs `@pytest.mark.postgres`
  for RLS GUCs and JSONB operators (`make test-postgres`).
- **`prepare_mutation_resources`** — GlobalID parse → loaders → permission bag helper
  for mutation resolvers.
- **`register_global_id_type`** — optional encode-side registry for non-`*_id` FK fields
  (`strawberry_alchemy.mapping`).
- **`QueryAnalyzer(on_report=...)`** — hook to export `QueryReport` into OTel/metrics.
- **MkDocs** — `mkdocs.yml` + `make docs` / `make docs-serve` (Material theme).
- Coverage `fail_under = 68`; `make ci` ≡ `ci-strict` (lint + mypy + test + build).

### Changed

- Local + CI toolchain is pinned with **mise** (`mise.toml`);
  GitHub Actions uses `jdx/mise-action` and the same Make targets as developers.
- Docs honesty: README / index version floors and feature callouts; nested-ACL behavior
  documented; blog example no longer billed as the full API surface.
- `IdentityLike` is a stable identity protocol (experimental note removed).
- `examples/blog` uses `SoftDeleteMixin` / `soft_delete_field` and
  `prepare_mutation_resources` on delete.

### Fixed

- Postgres CI JSONB key-filter test now uses a Strawberry localized filter input
  (raw dicts were incorrectly treated as JSONB equality binds).

## [0.4.0] — 2026-11-03

### Added

- **Postgres RLS session GUCs** — `apply_rls_context`, `set_rls_guc`, and
  `clear_rls_context` set transaction-local `app.*` settings for app-owned
  `CREATE POLICY` DDL. See [docs/postgres-rls.md](docs/postgres-rls.md).

## [0.3.0] — 2026-11-03

### Added

- **`AnnotateAncestry`** — generic recursive parent-walk CTE (`value_mode`
  `"ids"` / `"chain"`, dialect-aware aggregates).
- **`DeletionReport` / `DeletionFailure` / `DeletionPartialFailure`** —
  `BaseRepository.delete` always returns a report; `strict=True` raises on
  recorded handler failures; handlers expose `report` / `reset_report`.
- **Soft-delete helpers** — optional `soft_delete_field` ClassVar,
  `soft_delete()`, `include_deleted` on reads, and `SoftDeleteMixin`.
- **JSONB filter lookups** — `jsonb_contains`, `jsonb_contained_by`,
  `jsonb_has_key`, `jsonb_has_any`, `jsonb_has_all`, `jsonb_path` plus
  `JSONFilter` input (Postgres JSONB columns).

## [0.2.3] — 2026-11-03

### Added

- Per-call `access_filter` override on `resolve_node` / `resolve_nodes` /
  `resolve_list` / `resolve_connection` (class or instance).
- `QueryAnalyzer.end()` stamps wall-clock duration; `record_query` accepts
  `duration_ms`, and the optimizer records per-statement execute timing.

### Fixed

- Cleared remaining mypy `strict` debt across the public package surface.

### Changed

- CI `typecheck` is now a hard gate; `build` requires lint, typecheck, and test.

### Tests

- `resolve_*` ClassVar ACL vs per-call override, including `totalCount`.

## [0.2.2] — 2026-11-02

### Fixed

- GlobalID decoding in permissions input parsing now tolerates Strawberry
  `InvalidGlobalIDError` (and related decode failures) without raising.

### Tests

- Repository `add_related` / `remove_related` coverage.
- FilterBuilder unknown lookup / unknown field error coverage.

## [0.2.1] — 2026-11-02

### Added

- **`examples/blog`** — self-contained Post/Comment sketch covering access filters,
  `OR` filters, `CUSTOM_FILTERS`, `@optimize_field`, ClassVar repositories, and
  `BaseDeletionHandler`, with tests under `tests/examples/`.

### Documentation

- README and getting-started link to the blog example as the canonical walkthrough.

## [0.2.0] — 2026-11-02

### Added

- **Typed selection helpers** — `FieldPath`, `FieldSelection`, `RelayConnectionSelection`,
  `parse_selection_tree`, `extract_at_path` (Relay `edges`/`node` vs domain fields).
- **`CUSTOM_FILTERS` on `BaseNodeType`** — auto-wires `_custom_filters_registry` for the
  query optimizer when set on a subclass.
- **`BaseRepository` ClassVar constructor** — declare `model_cls` / `schema_cls` on the
  subclass and construct with `SomeRepository(session)` (explicit ctor args still work).

### Changed

- Dependency floors: `strawberry-graphql>=0.339.1`, `sqlalchemy[asyncio]>=2.1.6`,
  `pydantic>=2.14.2`, `python-dateutil>=4.0`.
- `resolve_connection` now takes `db_execution_lock` like node/list resolve.
- `access_filter` accepts a filter **class** or instance.

### Fixed

- **Root / nested `OR` and `AND`** — multi-field branches are `and_`-combined inside each
  arm instead of being flattened into sibling OR/AND clauses; `build_filter_dict`
  preserves `AND` as a list of branch dicts.

## [0.1.6] — 2026-11-02

### Added

- Make DX targets: `help`, `sync` / `sync-frozen`, `doctor`, `check-versions`,
  `hooks`, and `test ARGS=…` (Make + uv; no Mise).
- `.pre-commit-config.yaml` (ruff).
- CI runs `pytest-cov` and a non-blocking `mypy` job (hard gate once typing
  debt is cleared); Dependabot watches `uv` instead of npm.
- Release workflow uses `--frozen` sync, uploads `dist/` between jobs, and
  attaches built artifacts to the GitHub Release.
- [docs/roadmap.md](docs/roadmap.md) for planned fixes, hardening, and features.
- Regression fixtures (expected failures) for root `OR`/`AND` filter bugs and
  typed selection-tree work targeted at 0.2.0.

### Fixed

- Documentation now treats `access_filter` as a **class** `ClassVar` (instances
  remain supported).
- Clarified that **soft-delete** and **`DateTimeProcessor`** were never part of
  the public API despite older changelog wording.

## [0.1.5] — 2026-08-19

### Fixed

- **GlobalID mapping is now annotation-driven.** `map_sqlalchemy_to_type` converted
  scalar fields to `GlobalID` only when the field name ended in `_id`, so fields
  annotated as `GlobalID` with another suffix (e.g. `locked_by`) leaked the raw
  UUID into the constructed type. Conversion now keys off the field's type
  annotation, and `create_global_id_from_field` no longer assumes an `_id` suffix.
- **Real `edges` fields are no longer dropped as Relay connection wrappers.**
  `extract_model_fields`, `collect_requested_fields`, `collect_requested_fields_recursive`
  and `build_query_with_selected_fields` treated every field literally named
  `edges` as Relay connection syntax, so a domain relationship named `edges`
  (e.g. `Workflow.edges`) was never eager-loaded or mapped and always resolved
  to `[]`. Only `edges` selections containing a `node` subfield are now treated
  as a connection.

## [0.1.4] — 2026-08-16

### Documentation

- Added a `docs/` site covering models, types, queries, the query optimizer,
  `@optimize_field` hints, filtering, repositories, mapping, permissions, and a
  full API reference.
- Rewrote the README with a plain quick-start example and links to the docs.

## [0.1.3] — 2026-08-15

### Added

- **`SelectColumns`** — `@optimize_field(SelectColumns("col_a", "col_b"))` undeferrs
  same-model scalar columns when a computed GraphQL field is selected, so resolvers
  can read deferred storage columns without per-row repository hydrates.

## [0.1.2] — 2026-06-25

### Fixed

- Datetime serialization
- coercing unsets
- optional exclude

## [0.1.1] — 2026-06-14

### Added

- Added a complete usage example to the README.

### Documentation

- Improved setup and usage documentation.
- Documented automatic query optimization features.

## [0.1.0] — 2026-06-13

### Added

- **QueryOptimizer** — automatic join/load strategy selection from Strawberry selection sets.
- **FilterBuilder** — declarative SQLAlchemy filter generation from Strawberry inputs.
- **BaseRepository** — generic async CRUD with soft-/hard-delete and lifecycle hooks.
- **Relay pagination** — `OptimizedListConnection`, `Edge`, `PageInfo`, `SliceMetadata`.
- **ListResult** — `items + total_count` wrapper type.
- **BaseNodeType** — Strawberry Relay `Node` with UUID id.
- **Mapping helpers** — `map_sqlalchemy_to_type`, `map_sqlalchemy_list_to_types`.
- **Filtering inputs** — `IDFilter`, `StringFilter`, `IntFilter`, `BooleanFilter`, `DateTimeFilter`, `EnumFilter`.
- **Access-control filters** — `AccessControlFilter`, `AccessControlMeta`.
- **Models** — `Base` declarative base with UUID PK, `created_at`, `updated_at`.
- **Utilities** — `camel_to_snake`, `DateTimeProcessor`, `Ordering` enum, `NotFoundError`.
- **Permissions module** — `IsAuthenticated`, `RolePermission`, `OwnerPermission`, `ObjectAccessPermission`, `BasePermissionResolver`, `ResourceInstances`, input parsing helpers, `fetch_and_check_permissions`.
- **Schema module** — `BaseSchema` Pydantic base with `dump_for_db()`, `to_type()`, and skip-unloaded-relationships validator.
- **CI workflow** — lint, test, build via GitHub Actions.

[Unreleased]: https://github.com/Alteian/strawberry-alchemy/compare/v0.15.0...HEAD
[0.15.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/Alteian/strawberry-alchemy/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.8.1...v0.9.0
[0.8.1]: https://github.com/Alteian/strawberry-alchemy/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/Alteian/strawberry-alchemy/compare/v0.7.3...v0.8.0
[0.7.3]: https://github.com/Alteian/strawberry-alchemy/compare/v0.7.2...v0.7.3
[0.1.5]: https://github.com/Alteian/strawberry-alchemy/compare/v0.1.4...v0.1.5
[0.1.4]: https://github.com/Alteian/strawberry-alchemy/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/Alteian/strawberry-alchemy/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/Alteian/strawberry-alchemy/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/Alteian/strawberry-alchemy/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Alteian/strawberry-alchemy/releases/tag/v0.1.0

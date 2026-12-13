"""Generate Strawberry filter / order inputs from SQLAlchemy mapped models."""

from __future__ import annotations

import enum
import logging
import warnings
from typing import TYPE_CHECKING, Any

import strawberry
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Uuid,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import DeclarativeBase, InspectionAttr, Mapper, RelationshipProperty, class_mapper

from strawberry_alchemy.filtering.inputs import (
    BooleanFilter,
    DateFilter,
    DateTimeFilter,
    DecimalFilter,
    EnumFilter,
    FloatFilter,
    IDFilter,
    IntFilter,
    JSONFilter,
    StringFilter,
)
from strawberry_alchemy.filtering.scaffolding import filter_input, order_input

if TYPE_CHECKING:
    from sqlalchemy.sql.type_api import TypeEngine

logger = logging.getLogger("strawberry_alchemy.filtering.codegen")

__all__ = ("filter_from_model", "order_from_model")

try:
    from sqlalchemy.dialects.postgresql import JSONB as PGJSONB
    from sqlalchemy.dialects.postgresql import UUID as PGUUID
except ImportError:  # pragma: no cover
    PGJSONB = None  # type: ignore[assignment,misc]
    PGUUID = None  # type: ignore[assignment,misc]


def _column_filter_type(col_type: TypeEngine[Any]) -> type[Any] | None:
    """Map a SQLAlchemy column type to a strawberry-alchemy filter input class."""
    if isinstance(col_type, (String, Text)):
        return StringFilter
    if isinstance(col_type, (Integer, BigInteger, SmallInteger)):
        return IntFilter
    if isinstance(col_type, Float):
        return FloatFilter
    if isinstance(col_type, Numeric):
        return DecimalFilter
    if isinstance(col_type, Boolean):
        return BooleanFilter
    if isinstance(col_type, Date) and not isinstance(col_type, DateTime):
        return DateFilter
    if isinstance(col_type, DateTime):
        return DateTimeFilter
    if isinstance(col_type, Uuid):
        return IDFilter
    if PGUUID is not None and isinstance(col_type, PGUUID):
        return IDFilter
    if isinstance(col_type, JSON):
        return JSONFilter
    if PGJSONB is not None and isinstance(col_type, PGJSONB):
        return JSONFilter
    if isinstance(col_type, SAEnum):
        enum_class = getattr(col_type, "enum_class", None)
        if enum_class is not None and issubclass(enum_class, enum.Enum):
            return EnumFilter[enum_class]  # type: ignore[valid-type]
        return None
    # Python uuid often stored via Uuid / PG UUID — also catch dialect-generic
    type_name = type(col_type).__name__.lower()
    if type_name in {"uuid", "uniqueidentifier"}:
        return IDFilter
    return None


def _iter_mapped_columns(model: type[DeclarativeBase]) -> list[tuple[str, TypeEngine[Any]]]:
    mapper: Mapper[Any] = class_mapper(model)
    columns: list[tuple[str, TypeEngine[Any]]] = []
    for attr in mapper.attrs:
        if isinstance(attr, RelationshipProperty):
            continue
        if not isinstance(attr, InspectionAttr):
            continue
        # ColumnProperty and similar
        columns_prop = getattr(attr, "columns", None)
        if not columns_prop:
            continue
        col = columns_prop[0]
        columns.append((attr.key, col.type))
    return columns


def _iter_relationship_names(model: type[DeclarativeBase]) -> list[str]:
    mapper: Mapper[Any] = class_mapper(model)
    return [attr.key for attr in mapper.attrs if isinstance(attr, RelationshipProperty)]


def _select_fields(
    model: type[DeclarativeBase],
    *,
    include: set[str] | None,
    exclude: set[str],
) -> list[tuple[str, TypeEngine[Any]]]:
    fields = _iter_mapped_columns(model)
    if include is not None:
        include_set = include
        fields = [(name, t) for name, t in fields if name in include_set]
        missing = include_set - {name for name, _ in fields}
        if missing:
            raise ValueError(f"include names not found on {model.__name__}: {sorted(missing)}")
    return [(name, t) for name, t in fields if name not in exclude]


def filter_from_model(
    model: type[Any],
    *,
    name: str | None = None,
    include: set[str] | list[str] | tuple[str, ...] | None = None,
    exclude: set[str] | list[str] | tuple[str, ...] = (),
    extra: dict[str, Any] | None = None,
    include_relationships: bool = False,
) -> type[Any]:
    """Build a ``@filter_input`` class from a SQLAlchemy mapped model's columns.

    Relationships are skipped unless ``include_relationships=True`` (then each
    relation gets a nested ``dict[str, Any] | None`` stub for hand-tuning).
    Unknown column types are skipped with a warning.
    Use ``extra`` for custom filter fields (e.g. ``{"title_search": str | None}``)::

        PostFilter = filter_from_model(
            Post,
            exclude={"deleted_at"},
            extra={"title_search": str | None},
        )
    """
    include_set = set(include) if include is not None else None
    exclude_set = set(exclude)
    annotations: dict[str, Any] = {}
    defaults: dict[str, Any] = {}

    for field_name, col_type in _select_fields(model, include=include_set, exclude=exclude_set):
        filter_cls = _column_filter_type(col_type)
        if filter_cls is None:
            warnings.warn(
                f"filter_from_model({model.__name__}): skipping column {field_name!r} "
                f"(unsupported type {type(col_type).__name__})",
                stacklevel=2,
            )
            continue
        annotations[field_name] = filter_cls | None
        defaults[field_name] = strawberry.UNSET

    if include_relationships:
        for rel_name in _iter_relationship_names(model):
            if rel_name in exclude_set:
                continue
            if include_set is not None and rel_name not in include_set:
                continue
            annotations[rel_name] = dict[str, Any] | None
            defaults[rel_name] = strawberry.UNSET

    if extra:
        for field_name, annotation in extra.items():
            annotations[field_name] = annotation
            defaults[field_name] = strawberry.UNSET

    if not annotations:
        raise ValueError(f"filter_from_model({model.__name__}): no filterable columns")

    class_name = name or f"{model.__name__}Filter"
    namespace: dict[str, Any] = {
        "__annotations__": annotations,
        "__module__": getattr(model, "__module__", "strawberry_alchemy.filtering.codegen"),
        **defaults,
    }
    cls = type(class_name, (), namespace)
    return filter_input(cls)


def order_from_model(
    model: type[Any],
    *,
    name: str | None = None,
    include: set[str] | list[str] | tuple[str, ...] | None = None,
    exclude: set[str] | list[str] | tuple[str, ...] = (),
) -> type[Any]:
    """Build an order input from a model's mapped column names.

    Uses the same column selection rules as ``filter_from_model`` (no relationships)::

        PostOrder = order_from_model(Post, include={"title", "created_at"})
    """
    include_set = set(include) if include is not None else None
    exclude_set = set(exclude)
    fields = [field_name for field_name, _ in _select_fields(model, include=include_set, exclude=exclude_set)]
    if not fields:
        raise ValueError(f"order_from_model({model.__name__}): no orderable columns")
    class_name = name or f"{model.__name__}Order"
    return order_input(*fields, name=class_name)

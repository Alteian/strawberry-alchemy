"""Architecture helpers: DDD, CQRS, Hexagonal, SPLE, and typed results."""

from strawberry_alchemy.architecture.cqrs import (
    Command,
    CommandMeta,
    MessageBus,
    Query,
    command_handler,
    get_command_bus,
    query_handler,
    reset_command_bus,
)
from strawberry_alchemy.architecture.ddd import (
    AggregateRoot,
    DomainEvent,
    Identifiable,
    ValueObject,
)
from strawberry_alchemy.architecture.hexagonal import (
    AdapterContext,
    InboundPort,
    OutboundPort,
    Port,
    UnitOfWork,
    provide,
    unit_of_work,
)
from strawberry_alchemy.architecture.results import (
    DomainError,
    Err,
    MutationOutcome,
    Ok,
    Result,
    err,
    ok,
)
from strawberry_alchemy.architecture.sple import (
    ExtensionPoint,
    Feature,
    FeatureRegistry,
    feature_required,
    get_feature_registry,
    reset_feature_registry,
)

__all__ = (
    "AdapterContext",
    "AggregateRoot",
    "Command",
    "CommandMeta",
    "DomainError",
    "DomainEvent",
    "Err",
    "ExtensionPoint",
    "Feature",
    "FeatureRegistry",
    "Identifiable",
    "InboundPort",
    "MessageBus",
    "MutationOutcome",
    "Ok",
    "OutboundPort",
    "Port",
    "Query",
    "Result",
    "UnitOfWork",
    "ValueObject",
    "command_handler",
    "err",
    "feature_required",
    "get_command_bus",
    "get_feature_registry",
    "ok",
    "provide",
    "query_handler",
    "reset_command_bus",
    "reset_feature_registry",
    "unit_of_work",
)

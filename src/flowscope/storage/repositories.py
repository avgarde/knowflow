"""Typed repositories backed by the metadata store."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Generic, TypeVar

from pydantic import BaseModel

from flowscope.schemas.core import CanonicalState, Flow, RawObservation, Trace, TraceStep, Transition
from flowscope.storage.base import MetadataStore, Repository

ModelT = TypeVar("ModelT", bound=BaseModel)


class PydanticRepository(Repository[ModelT], Generic[ModelT]):
    """Base repository for serialized Pydantic models."""

    namespace: str
    model_type: type[ModelT]
    id_field: str

    def __init__(self, store: MetadataStore) -> None:
        self.store = store

    def put(self, record: ModelT) -> None:
        """Persist a typed Pydantic model."""

        record_id = getattr(record, self.id_field)
        self.store.put(self.namespace, str(record_id), record.model_dump_json())

    def get(self, record_id: str) -> ModelT | None:
        """Load a typed Pydantic model by ID."""

        payload = self.store.get(self.namespace, record_id)
        if payload is None:
            return None
        return self.model_type.model_validate_json(payload)

    def list(self) -> Sequence[ModelT]:
        """List all records for the repository."""

        return [self.model_type.model_validate_json(payload) for payload in self.store.list(self.namespace)]


class ObservationRepository(PydanticRepository[RawObservation]):
    """Repository for raw observations."""

    namespace = "observations"
    model_type = RawObservation
    id_field = "observation_id"


class StateRepository(PydanticRepository[CanonicalState]):
    """Repository for canonical states."""

    namespace = "states"
    model_type = CanonicalState
    id_field = "state_id"


class TransitionRepository(PydanticRepository[Transition]):
    """Repository for transitions."""

    namespace = "transitions"
    model_type = Transition
    id_field = "transition_id"


class TraceRepository(PydanticRepository[Trace]):
    """Repository for traces."""

    namespace = "traces"
    model_type = Trace
    id_field = "trace_id"


class TraceStepRepository(PydanticRepository[TraceStep]):
    """Repository for trace steps."""

    namespace = "trace_steps"
    model_type = TraceStep
    id_field = "step_id"


class FlowRepository(PydanticRepository[Flow]):
    """Repository for synthesized flows."""

    namespace = "flows"
    model_type = Flow
    id_field = "flow_id"

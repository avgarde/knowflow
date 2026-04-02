"""Storage interfaces for replayable metadata and events."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, TypeVar

from pydantic import BaseModel

ModelT = TypeVar("ModelT", bound=BaseModel)


class MetadataStore(Protocol):
    """Persistence interface for structured metadata records."""

    def put(self, namespace: str, record_id: str, payload_json: str) -> None:
        """Insert or replace a serialized metadata record."""

    def get(self, namespace: str, record_id: str) -> str | None:
        """Load a serialized record by namespace and ID."""

    def list(self, namespace: str) -> list[str]:
        """List serialized records for a namespace."""


class AppendOnlyEventLog(Protocol):
    """Append-only event sink for runtime replay and audit trails."""

    def append(self, event_type: str, payload: BaseModel | dict[str, object]) -> int:
        """Append an event and return its sequence number."""

    def read_all(self) -> list[dict[str, object]]:
        """Read all persisted events in insertion order."""


class Repository(Protocol[ModelT]):
    """Repository interface for typed records."""

    def put(self, record: ModelT) -> None:
        """Persist a record."""

    def get(self, record_id: str) -> ModelT | None:
        """Load a record by ID."""

    def list(self) -> Sequence[ModelT]:
        """List all records for the repository."""

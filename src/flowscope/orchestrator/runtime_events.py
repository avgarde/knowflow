"""Runtime event models."""

from __future__ import annotations

from pydantic import Field

from flowscope.schemas.core import StrictModel


class RuntimeEvent(StrictModel):
    """Structured in-process runtime event."""

    event_id: str
    run_id: str
    event_type: str
    action_count: int = Field(ge=0)
    state_id: str | None = None
    payload: dict[str, str] = Field(default_factory=dict)

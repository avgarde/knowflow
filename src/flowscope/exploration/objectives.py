"""Exploration objective models."""

from __future__ import annotations

from pydantic import Field

from flowscope.schemas.core import ActionType, StrictModel


class ExplorationObjective(StrictModel):
    """Deterministic exploration objective derived from a state."""

    objective_id: str
    state_id: str
    target_element_id: str | None = None
    action_type: ActionType = ActionType.CLICK
    value: str | None = None
    objective_type: str = "interact"
    depth: int = Field(ge=0)
    novelty_score: float = Field(ge=0.0, le=1.0)
    model_score: float = Field(default=0.0, ge=0.0, le=1.0)
    rationale: str

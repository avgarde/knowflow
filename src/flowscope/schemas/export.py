"""Versioned export schemas."""

from __future__ import annotations

from pydantic import Field

from flowscope.constants import SCHEMA_VERSION
from flowscope.schemas.core import (
    AppModel,
    CanonicalState,
    Flow,
    RawObservation,
    StrictModel,
    TargetConfig,
    Trace,
    Transition,
)


class ExportBundle(StrictModel):
    """Top-level deterministic export payload."""

    schema_version: str = Field(default=SCHEMA_VERSION)
    run_id: str
    target: TargetConfig
    observations: list[RawObservation] = Field(default_factory=list)
    states: list[CanonicalState] = Field(default_factory=list)
    transitions: list[Transition] = Field(default_factory=list)
    traces: list[Trace] = Field(default_factory=list)
    flows: list[Flow] = Field(default_factory=list)
    app_model: AppModel | None = None

"""Stable JSON export service."""

from __future__ import annotations

import json
from pathlib import Path

from flowscope.appmodel import AppModelEnricher, AppModelInferenceService, DeterministicAppModelEnricher
from flowscope.schemas.export import ExportBundle
from flowscope.schemas.core import TargetConfig
from flowscope.storage import (
    FlowRepository,
    ObservationRepository,
    StateRepository,
    TraceRepository,
    TransitionRepository,
)


class JsonExportService:
    """Builds and writes stable export bundles from persisted run data."""

    def __init__(
        self,
        *,
        observation_repository: ObservationRepository,
        state_repository: StateRepository,
        transition_repository: TransitionRepository,
        trace_repository: TraceRepository,
        flow_repository: FlowRepository,
        app_model_inference: AppModelInferenceService | None = None,
        app_model_enricher: AppModelEnricher | None = None,
    ) -> None:
        self.observations = observation_repository
        self.states = state_repository
        self.transitions = transition_repository
        self.traces = trace_repository
        self.flows = flow_repository
        self.app_model_inference = app_model_inference or AppModelInferenceService()
        self.app_model_enricher = app_model_enricher or DeterministicAppModelEnricher()

    def build_bundle(self, *, run_id: str, target: TargetConfig) -> ExportBundle:
        """Assemble a deterministic export bundle."""

        prefix = f"{run_id}:"
        observations = sorted(
            [item for item in self.observations.list() if item.observation_id.startswith(prefix)],
            key=lambda item: item.observation_id,
        )
        states = sorted(
            [item for item in self.states.list() if item.state_id.startswith(prefix)],
            key=lambda item: item.state_id,
        )
        transitions = sorted(
            [item for item in self.transitions.list() if item.transition_id.startswith(prefix)],
            key=lambda item: item.transition_id,
        )
        traces = sorted(
            [item for item in self.traces.list() if item.trace_id.startswith(prefix)],
            key=lambda item: item.trace_id,
        )
        flows = sorted(
            [item for item in self.flows.list() if item.flow_id.startswith(prefix)],
            key=lambda item: item.flow_id,
        )
        app_model = self.app_model_inference.infer(
            run_id=run_id,
            target=target,
            states=states,
            transitions=transitions,
        )
        app_model = self.app_model_enricher.enrich(
            app_model=app_model,
            target=target,
            states=states,
            observations=observations,
        )

        return ExportBundle(
            run_id=run_id,
            target=target,
            observations=observations,
            states=states,
            transitions=transitions,
            traces=traces,
            flows=flows,
            app_model=app_model,
        )

    def export_to_path(self, *, run_id: str, target: TargetConfig, path: Path) -> ExportBundle:
        """Write a stable JSON export bundle to disk."""

        bundle = self.build_bundle(run_id=run_id, target=target)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self._serialize_bundle(bundle), encoding="utf-8")
        return bundle

    def _serialize_bundle(self, bundle: ExportBundle) -> str:
        return json.dumps(bundle.model_dump(mode="json"), indent=2, sort_keys=True)

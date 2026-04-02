"""Stable export service tests."""

from pathlib import Path

from flowscope.export import JsonExportService
from flowscope.schemas.core import CanonicalState, Flow, Platform, RawObservation, TargetConfig, Trace, Transition
from flowscope.storage import (
    FlowRepository,
    ObservationRepository,
    SQLiteMetadataStore,
    StateRepository,
    TraceRepository,
    TransitionRepository,
)


def seed_export_store(tmp_path: Path) -> tuple[JsonExportService, TargetConfig]:
    store = SQLiteMetadataStore(tmp_path / "export.db")
    observations = ObservationRepository(store)
    states = StateRepository(store)
    transitions = TransitionRepository(store)
    traces = TraceRepository(store)
    flows = FlowRepository(store)

    observations.put(
        RawObservation(observation_id="run-1:obs-2", platform=Platform.WEB, url="https://example.test/2")
    )
    observations.put(
        RawObservation(observation_id="run-1:obs-1", platform=Platform.WEB, url="https://example.test/1")
    )
    observations.put(
        RawObservation(observation_id="other-run:obs-1", platform=Platform.WEB, url="https://example.test/other")
    )
    states.put(CanonicalState(state_id="run-1:state-2", fingerprint="fp-2", semantic_summary="Results"))
    states.put(CanonicalState(state_id="run-1:state-1", fingerprint="fp-1", semantic_summary="Home"))
    transitions.put(
        Transition(
            transition_id="run-1:transition-1",
            from_state_id="run-1:state-1",
            to_state_id="run-1:state-2",
            action_id="run-1:action-1",
            success=True,
        )
    )
    traces.put(Trace(trace_id="run-1:trace-1", target_app_id="travel-mini", step_ids=["run-1:step-1", "run-1:step-2"]))
    traces.put(Trace(trace_id="other-run:trace-1", target_app_id="travel-mini", step_ids=["other-run:step-1"]))
    flows.put(
        Flow(
            flow_id="run-1:flow-1",
            name="Home To Results",
            intent="Navigate from home to results",
            achieved_goal="Reach a results view",
            step_ids=["run-1:step-1", "run-1:step-2"],
            state_ids=["run-1:state-1", "run-1:state-2"],
            transition_ids=["run-1:transition-1"],
            score=0.8,
            evidence_refs=["run-1:obs-1", "run-1:obs-2"],
        )
    )
    flows.put(
        Flow(
            flow_id="other-run:flow-1",
            name="Other Run Flow",
            intent="Other run flow",
            achieved_goal="Navigate to Other",
            step_ids=["other-run:step-1"],
            state_ids=["other-run:state-1"],
            score=0.2,
            evidence_refs=["other-run:obs-1"],
        )
    )

    exporter = JsonExportService(
        observation_repository=observations,
        state_repository=states,
        transition_repository=transitions,
        trace_repository=traces,
        flow_repository=flows,
    )
    target = TargetConfig(app_id="travel-mini", platform=Platform.WEB, start_url="https://example.test")
    return exporter, target


def test_export_service_builds_stable_sorted_bundle(tmp_path: Path) -> None:
    exporter, target = seed_export_store(tmp_path)

    bundle = exporter.build_bundle(run_id="run-1", target=target)

    assert [item.observation_id for item in bundle.observations] == ["run-1:obs-1", "run-1:obs-2"]
    assert [item.state_id for item in bundle.states] == ["run-1:state-1", "run-1:state-2"]
    assert bundle.schema_version == "0.1.0"
    assert bundle.app_model is not None
    assert bundle.app_model.entry_state_id == "run-1:state-1"


def test_export_service_writes_stable_json(tmp_path: Path) -> None:
    exporter, target = seed_export_store(tmp_path)
    export_path = tmp_path / "exports" / "run-1.json"

    bundle = exporter.export_to_path(run_id="run-1", target=target, path=export_path)
    exported = export_path.read_text(encoding="utf-8")

    assert bundle.run_id == "run-1"
    assert '"schema_version": "0.1.0"' in exported
    assert '"flow_id": "run-1:flow-1"' in exported
    assert "other-run:flow-1" not in exported

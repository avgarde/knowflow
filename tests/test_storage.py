"""Persistence and artifact storage tests."""

from pathlib import Path

from flowscope.schemas import CanonicalState, Flow, RawObservation, Trace, Transition
from flowscope.schemas.core import Platform
from flowscope.storage import (
    ArtifactManager,
    FlowRepository,
    JsonlEventLog,
    ObservationRepository,
    SQLiteMetadataStore,
    StateRepository,
    TraceRepository,
    TransitionRepository,
)


def test_artifact_manager_writes_stable_relative_paths(tmp_path: Path) -> None:
    manager = ArtifactManager(tmp_path / "artifacts")

    text_ref = manager.write_text("run-1", "observations", "obs-1.html", "<html></html>")
    bytes_ref = manager.write_bytes("run-1", "screenshots", "shot-1.png", b"png-data")

    assert text_ref == "run-1/observations/obs-1.html"
    assert bytes_ref == "run-1/screenshots/shot-1.png"
    assert manager.resolve(text_ref).read_text(encoding="utf-8") == "<html></html>"
    assert manager.resolve(bytes_ref).read_bytes() == b"png-data"


def test_sqlite_repositories_round_trip_records(tmp_path: Path) -> None:
    store = SQLiteMetadataStore(tmp_path / "metadata" / "flowscope.db")

    observations = ObservationRepository(store)
    states = StateRepository(store)
    transitions = TransitionRepository(store)
    traces = TraceRepository(store)
    flows = FlowRepository(store)

    observation = RawObservation(
        observation_id="obs-1",
        platform=Platform.WEB,
        screenshot_path="run-1/screenshots/shot-1.png",
        url="https://example.test",
    )
    state = CanonicalState(
        state_id="state-1",
        fingerprint="fingerprint-1",
        semantic_summary="Search page",
    )
    transition = Transition(
        transition_id="transition-1",
        from_state_id="state-1",
        to_state_id="state-2",
        action_id="action-1",
        success=True,
    )
    trace = Trace(trace_id="trace-1", target_app_id="example-app", step_ids=["step-1"])
    flow = Flow(
        flow_id="flow-1",
        name="Search",
        intent="Search",
        achieved_goal="Reach a search experience",
        step_ids=["step-1"],
        state_ids=["state-1"],
        score=0.75,
    )

    observations.put(observation)
    states.put(state)
    transitions.put(transition)
    traces.put(trace)
    flows.put(flow)

    assert observations.get("obs-1") == observation
    assert states.get("state-1") == state
    assert transitions.get("transition-1") == transition
    assert traces.get("trace-1") == trace
    assert flows.get("flow-1") == flow
    assert [record.observation_id for record in observations.list()] == ["obs-1"]


def test_metadata_store_replaces_existing_record_by_explicit_id(tmp_path: Path) -> None:
    store = SQLiteMetadataStore(tmp_path / "metadata.db")
    repository = StateRepository(store)

    repository.put(
        CanonicalState(
            state_id="state-1",
            fingerprint="fingerprint-1",
            semantic_summary="Initial summary",
        )
    )
    repository.put(
        CanonicalState(
            state_id="state-1",
            fingerprint="fingerprint-1",
            semantic_summary="Updated summary",
        )
    )

    record = repository.get("state-1")

    assert record is not None
    assert record.semantic_summary == "Updated summary"
    assert len(repository.list()) == 1


def test_jsonl_event_log_is_append_only_and_replayable(tmp_path: Path) -> None:
    event_log = JsonlEventLog(tmp_path / "events" / "runtime.jsonl")

    first = event_log.append("observation.captured", {"observation_id": "obs-1"})
    second = event_log.append("transition.recorded", {"transition_id": "transition-1"})

    events = event_log.read_all()

    assert first == 1
    assert second == 2
    assert [event["event_type"] for event in events] == [
        "observation.captured",
        "transition.recorded",
    ]
    assert events[0]["payload"] == {"observation_id": "obs-1"}

"""Graph and trace persistence tests."""

from pathlib import Path

from flowscope.graph import GraphService
from flowscope.schemas.core import CanonicalState, Flow, Platform, RawObservation, Trace, TraceStep, Transition
from flowscope.storage import (
    FlowRepository,
    ObservationRepository,
    SQLiteMetadataStore,
    StateRepository,
    TraceRepository,
    TraceStepRepository,
    TransitionRepository,
)
from flowscope.traces import TraceService


def seed_graph_store(tmp_path: Path) -> tuple[
    ObservationRepository,
    StateRepository,
    TransitionRepository,
    TraceRepository,
    TraceStepRepository,
]:
    store = SQLiteMetadataStore(tmp_path / "graph.db")
    observations = ObservationRepository(store)
    states = StateRepository(store)
    transitions = TransitionRepository(store)
    traces = TraceRepository(store)
    trace_steps = TraceStepRepository(store)

    observations.put(
        RawObservation(
            observation_id="obs-1",
            platform=Platform.WEB,
            screenshot_path="run-1/screenshots/obs-1.png",
            url="https://example.test/home",
        )
    )
    observations.put(
        RawObservation(
            observation_id="obs-2",
            platform=Platform.WEB,
            screenshot_path="run-1/screenshots/obs-2.png",
            url="https://example.test/results",
        )
    )
    observations.put(
        RawObservation(
            observation_id="obs-3",
            platform=Platform.WEB,
            screenshot_path="run-1/screenshots/obs-3.png",
            url="https://example.test/detail",
        )
    )

    states.put(CanonicalState(state_id="state-1", fingerprint="fp-1", semantic_summary="Home"))
    states.put(CanonicalState(state_id="state-2", fingerprint="fp-2", semantic_summary="Results"))
    states.put(CanonicalState(state_id="state-3", fingerprint="fp-3", semantic_summary="Detail"))

    transitions.put(
        Transition(
            transition_id="transition-1",
            from_state_id="state-1",
            to_state_id="state-2",
            action_id="action-1",
            success=True,
        )
    )
    transitions.put(
        Transition(
            transition_id="transition-2",
            from_state_id="state-2",
            to_state_id="state-3",
            action_id="action-2",
            success=True,
        )
    )

    traces.put(Trace(trace_id="trace-1", target_app_id="travel-mini", step_ids=["step-1", "step-2", "step-3"]))
    trace_steps.put(
        TraceStep(
            step_id="step-1",
            trace_id="trace-1",
            index=0,
            state_id="state-1",
            observation_id="obs-1",
        )
    )
    trace_steps.put(
        TraceStep(
            step_id="step-2",
            trace_id="trace-1",
            index=1,
            state_id="state-2",
            observation_id="obs-2",
            action_id="action-1",
            transition_id="transition-1",
        )
    )
    trace_steps.put(
        TraceStep(
            step_id="step-3",
            trace_id="trace-1",
            index=2,
            state_id="state-3",
            observation_id="obs-3",
            action_id="action-2",
            transition_id="transition-2",
        )
    )
    return observations, states, transitions, traces, trace_steps


def test_graph_service_reconstructs_paths_and_transitions(tmp_path: Path) -> None:
    observations, states, transitions, traces, trace_steps = seed_graph_store(tmp_path)
    graph = GraphService(
        state_repository=states,
        transition_repository=transitions,
        trace_step_repository=trace_steps,
        observation_repository=observations,
    )

    assert graph.reconstruct_path("state-1", "state-3") == ["state-1", "state-2", "state-3"]
    outbound = graph.transitions_for_state("state-2")
    assert [transition.transition_id for transition in outbound] == ["transition-2"]


def test_graph_service_returns_replay_references(tmp_path: Path) -> None:
    observations, states, transitions, traces, trace_steps = seed_graph_store(tmp_path)
    graph = GraphService(
        state_repository=states,
        transition_repository=transitions,
        trace_step_repository=trace_steps,
        observation_repository=observations,
    )

    refs = graph.replay_references_for_state("state-2")

    assert len(refs) == 1
    assert refs[0].observation_id == "obs-2"
    assert refs[0].transition_id == "transition-1"


def test_trace_service_orders_steps_and_checks_replay_completeness(tmp_path: Path) -> None:
    observations, states, transitions, traces, trace_steps = seed_graph_store(tmp_path)
    trace_service = TraceService(
        trace_repository=traces,
        trace_step_repository=trace_steps,
        observation_repository=observations,
    )

    replay_steps = trace_service.replay_steps("trace-1")

    assert [step.step_id for step in replay_steps] == ["step-1", "step-2", "step-3"]
    assert replay_steps[1].screenshot_path == "run-1/screenshots/obs-2.png"
    assert trace_service.has_complete_replay("trace-1") is True

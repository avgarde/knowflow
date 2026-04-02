"""Flow synthesis tests with synthetic traces."""

from pathlib import Path

from flowscope.schemas.core import Platform, RawObservation, Trace, TraceStep
from flowscope.storage import ObservationRepository, SQLiteMetadataStore, TraceRepository, TraceStepRepository
from flowscope.synthesis import FlowSynthesizer
from flowscope.traces import TraceService


def build_trace_service(tmp_path: Path) -> tuple[TraceService, Trace]:
    store = SQLiteMetadataStore(tmp_path / "synthesis.db")
    observations = ObservationRepository(store)
    traces = TraceRepository(store)
    trace_steps = TraceStepRepository(store)

    trace = Trace(trace_id="trace-1", target_app_id="travel-mini", step_ids=["s1", "s2", "s3", "s4", "s5"])
    traces.put(trace)

    for observation_id in ["obs-1", "obs-2", "obs-3", "obs-4", "obs-5"]:
        observations.put(RawObservation(observation_id=observation_id, platform=Platform.WEB))

    trace_steps.put(TraceStep(step_id="s1", trace_id="trace-1", index=0, state_id="home", observation_id="obs-1"))
    trace_steps.put(
        TraceStep(
            step_id="s2",
            trace_id="trace-1",
            index=1,
            state_id="results",
            observation_id="obs-2",
            action_id="a1",
            transition_id="t1",
        )
    )
    trace_steps.put(
        TraceStep(
            step_id="s3",
            trace_id="trace-1",
            index=2,
            state_id="home",
            observation_id="obs-3",
            action_id="a2",
            transition_id="t2",
        )
    )
    trace_steps.put(
        TraceStep(
            step_id="s4",
            trace_id="trace-1",
            index=3,
            state_id="detail",
            observation_id="obs-4",
            action_id="a3",
            transition_id="t3",
        )
    )
    trace_steps.put(
        TraceStep(
            step_id="s5",
            trace_id="trace-1",
            index=4,
            state_id="confirmation",
            observation_id="obs-5",
            action_id="a4",
            transition_id="t4",
        )
    )

    service = TraceService(
        trace_repository=traces,
        trace_step_repository=trace_steps,
        observation_repository=observations,
    )
    return service, trace


def test_flow_synthesizer_collapses_oscillation_and_emits_flow(tmp_path: Path) -> None:
    trace_service, trace = build_trace_service(tmp_path)
    synthesizer = FlowSynthesizer(trace_service=trace_service)

    flows = synthesizer.synthesize(trace)

    assert len(flows) == 1
    assert flows[0].step_ids == ["s1", "s4", "s5"]
    assert flows[0].state_ids == ["home", "detail", "confirmation"]
    assert flows[0].transition_ids == ["t3", "t4"]
    assert flows[0].name == "Home to Confirmation"
    assert flows[0].achieved_goal == "Reach a successful completion state"
    assert flows[0].evidence_refs == ["obs-1", "obs-4", "obs-5"]


def test_flow_synthesizer_exposes_subflow_hooks(tmp_path: Path) -> None:
    trace_service, trace = build_trace_service(tmp_path)
    synthesizer = FlowSynthesizer(trace_service=trace_service)

    hooks = synthesizer.extract_subflow_hooks(trace)

    assert hooks == ["trace-1:segment:0:subflow-hook"]

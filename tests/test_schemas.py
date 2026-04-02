"""Schema validation and serialization tests."""

from pydantic import ValidationError

from flowscope.constants import SCHEMA_VERSION
from flowscope.schemas import (
    ActionProposal,
    CanonicalState,
    ConcreteAction,
    Element,
    ExportBundle,
    Flow,
    FlowAnnotation,
    MeaningfulnessScore,
    PerceivedState,
    RawObservation,
    SafetyDecision,
    TargetConfig,
    TaskHypothesis,
    Trace,
    TraceStep,
    Transition,
)
from flowscope.schemas.core import ActionType, Platform, SafetyDecisionType


def test_target_config_serializes_with_defaults() -> None:
    config = TargetConfig(app_id="travel-mini", platform=Platform.WEB)

    assert config.allowed_domains == []
    assert config.max_actions == 500
    assert config.model_dump()["platform"] == Platform.WEB


def test_element_rejects_unknown_fields() -> None:
    try:
        Element(
            element_id="el-1",
            platform=Platform.WEB,
            interactable=True,
            visible=True,
            enabled=True,
            unknown=True,
        )
    except ValidationError as exc:
        assert "unknown" in str(exc)
    else:
        raise AssertionError("Expected schema validation failure for extra field")


def test_action_proposal_requires_bounded_confidence() -> None:
    action = ConcreteAction(action_id="act-1", action_type=ActionType.CLICK)

    try:
        ActionProposal(
            proposal_id="prop-1",
            state_id="state-1",
            action=action,
            confidence=1.2,
        )
    except ValidationError as exc:
        assert "confidence" in str(exc)
    else:
        raise AssertionError("Expected schema validation failure for confidence")


def test_export_bundle_round_trip() -> None:
    observation = RawObservation(
        observation_id="obs-1",
        platform=Platform.WEB,
        screenshot_path="artifacts/obs-1.png",
        dom_html="<html></html>",
        url="https://example.test",
    )
    state = CanonicalState(
        state_id="state-1",
        fingerprint="fp-1",
        semantic_summary="Home page",
    )
    transition = Transition(
        transition_id="tr-1",
        from_state_id="state-1",
        to_state_id="state-2",
        action_id="act-1",
        success=True,
    )
    trace = Trace(trace_id="trace-1", target_app_id="travel-mini", step_ids=["step-1"])
    score = MeaningfulnessScore(overall=0.82, coherence=0.9, efficiency=0.7)
    annotation = FlowAnnotation(
        annotation_id="ann-1",
        flow_id="flow-1",
        title="Search flights",
        description="Completes a flight search.",
        evidence_refs=["obs-1", "tr-1"],
    )
    flow = Flow(
        flow_id="flow-1",
        name="Search Flights",
        intent="Search for flights",
        achieved_goal="Reach a results view",
        step_ids=["step-1"],
        state_ids=["state-1"],
        score=0.82,
        score_breakdown=score,
        annotations=[annotation],
        evidence_refs=["obs-1"],
    )
    bundle = ExportBundle(
        run_id="run-1",
        target=TargetConfig(app_id="travel-mini", platform=Platform.WEB),
        observations=[observation],
        states=[state],
        transitions=[transition],
        traces=[trace],
        flows=[flow],
    )

    round_trip = ExportBundle.model_validate_json(bundle.model_dump_json())

    assert round_trip.schema_version == SCHEMA_VERSION
    assert round_trip.flows[0].annotations[0].title == "Search flights"


def test_trace_and_step_models_validate() -> None:
    step = TraceStep(
        step_id="step-1",
        trace_id="trace-1",
        index=0,
        state_id="state-1",
        observation_id="obs-1",
        action_id="act-1",
        transition_id="tr-1",
    )

    assert step.index == 0


def test_perceived_state_preserves_normalized_elements() -> None:
    state = PerceivedState(
        raw_state_id="obs-1",
        platform=Platform.WEB,
        visible_text=["Home", "Search"],
        elements=[
            Element(
                element_id="el-1",
                platform=Platform.WEB,
                role="button",
                text="Search",
                interactable=True,
                visible=True,
                enabled=True,
            )
        ],
    )

    assert state.elements[0].role == "button"


def test_safety_and_task_models_serialize() -> None:
    decision = SafetyDecision(
        decision_id="safe-1",
        proposal_id="prop-1",
        decision=SafetyDecisionType.DENY,
        reasons=["Blocked payment action"],
    )
    hypothesis = TaskHypothesis(
        hypothesis_id="hyp-1",
        state_id="state-2",
        intent="Review cart",
        evidence_refs=["obs-5"],
        confidence=0.65,
    )

    assert decision.model_dump()["decision"] == SafetyDecisionType.DENY
    assert hypothesis.model_dump()["intent"] == "Review cart"

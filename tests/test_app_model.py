"""App-model inference tests."""

from flowscope.appmodel import AppModelInferenceService
from flowscope.schemas.core import CanonicalState, Platform, TargetConfig, Transition


def test_app_model_inference_recognizes_gates_sections_and_semantics() -> None:
    service = AppModelInferenceService()
    target = TargetConfig(app_id="demo-app", platform=Platform.ANDROID)
    states = [
        CanonicalState(state_id="run:state:0", fingerprint="fp-0", semantic_summary="Permission Prompt"),
        CanonicalState(state_id="run:state:1", fingerprint="fp-1", semantic_summary="Search Results"),
        CanonicalState(state_id="run:state:2", fingerprint="fp-2", semantic_summary="Article Detail View"),
    ]
    transitions = [
        Transition(
            transition_id="run:transition:1",
            from_state_id="run:state:0",
            to_state_id="run:state:1",
            action_id="run:action:1",
            action_summary="Continue without sign in",
            success=True,
        ),
        Transition(
            transition_id="run:transition:2",
            from_state_id="run:state:1",
            to_state_id="run:state:2",
            action_id="run:action:2",
            action_summary="Open Result",
            success=True,
        ),
    ]

    model = service.infer(run_id="run", target=target, states=states, transitions=transitions)

    assert model.entry_state_id == "run:state:0"
    assert len(model.gates) == 1
    assert model.gates[0].gate_type.value == "permission"
    assert model.screens[1].archetype.value == "search_results"
    assert model.screens[2].section_id == "detail"
    assert model.transitions[0].semantic.value == "continue_guest"
    assert model.transitions[1].semantic.value == "select_result"

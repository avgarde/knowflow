"""Operator and safety governor tests."""

from pathlib import Path

from flowscope.canonicalization import Canonicalizer
from flowscope.exploration import ExplorationObjective
from flowscope.operator import OperatorAgent
from flowscope.orchestrator import RunOrchestrator
from flowscope.perception import WebPerceptionFrontend
from flowscope.safety import SafetyGovernor
from flowscope.schemas.core import ActionType, AuthConfig, AuthMode, Element, Platform, RawObservation, TargetConfig
from flowscope.storage import (
    JsonlEventLog,
    ObservationRepository,
    SQLiteMetadataStore,
    StateRepository,
    TraceRepository,
    TraceStepRepository,
    TransitionRepository,
)


def test_operator_creates_action_proposal_from_objective() -> None:
    operator = OperatorAgent()
    proposal = operator.propose(
        ExplorationObjective(
            objective_id="objective-1",
            state_id="state-1",
            target_element_id="#search",
            action_type=ActionType.CLICK,
            depth=0,
            novelty_score=0.9,
            rationale="Interact with button #search",
        ),
        action_id="action-1",
        proposal_id="proposal-1",
    )

    assert proposal.action.target_element_id == "#search"
    assert proposal.confidence == 0.9


def test_safety_governor_denies_blocked_actions() -> None:
    operator = OperatorAgent()
    governor = SafetyGovernor()
    proposal = operator.propose(
        ExplorationObjective(
            objective_id="objective-2",
            state_id="state-1",
            target_element_id="#payment-submit",
            action_type=ActionType.CLICK,
            objective_type="checkout",
            depth=0,
            novelty_score=0.8,
            rationale="Click payment button",
        ),
        action_id="action-2",
        proposal_id="proposal-2",
    )

    decision = governor.evaluate(proposal, decision_id="decision-1")

    assert decision.decision.value == "deny"
    assert decision.reasons


def test_safety_governor_allows_standard_permission_prompt_actions() -> None:
    operator = OperatorAgent()
    governor = SafetyGovernor()
    proposal = operator.propose(
        ExplorationObjective(
            objective_id="objective-3",
            state_id="state-1",
            target_element_id="com.android.permissioncontroller:id/permission_allow_button",
            action_type=ActionType.CLICK,
            depth=0,
            novelty_score=0.8,
            rationale="Interact with android.widget.Button Allow permission",
        ),
        action_id="action-3",
        proposal_id="proposal-3",
    )

    decision = governor.evaluate(proposal, decision_id="decision-2")

    assert decision.decision.value == "allow"
    assert decision.reasons == []


def test_safety_governor_denies_login_paths_when_auth_mode_is_avoid() -> None:
    operator = OperatorAgent()
    governor = SafetyGovernor(auth=AuthConfig(mode=AuthMode.AVOID))
    proposal = operator.propose(
        ExplorationObjective(
            objective_id="objective-4",
            state_id="state-1",
            target_element_id="xpath=//button[@text='Log in']",
            action_type=ActionType.CLICK,
            depth=0,
            novelty_score=0.2,
            rationale="Interact with android.widget.Button Log in",
        ),
        action_id="action-4",
        proposal_id="proposal-4",
    )

    decision = governor.evaluate(proposal, decision_id="decision-3")

    assert decision.decision.value == "deny"
    assert "auth policy" in decision.reasons[0]


class DenyAdapter:
    """Adapter with a blocked target available on the first page."""

    def __init__(self) -> None:
        self.closed = False

    def launch(self, target: TargetConfig) -> None:
        return None

    def goto(self, destination: str) -> None:
        return None

    def capture_observation(self, observation_id: str) -> RawObservation:
        return RawObservation(
            observation_id=observation_id,
            platform=Platform.WEB,
            dom_html="<html><body><button id='payment-submit'>Pay</button></body></html>",
            url="https://example.test/checkout",
            title="Checkout",
        )

    def list_interactable_handles(self) -> list[Element]:
        return [
            Element(
                element_id="#payment-submit",
                platform=Platform.WEB,
                role="button",
                text="Pay",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#payment-submit",
            )
        ]

    def execute(self, action: object) -> bool:
        raise AssertionError("Blocked action should not execute")

    def recover(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


def test_orchestrator_respects_safety_denials(tmp_path: Path) -> None:
    store = SQLiteMetadataStore(tmp_path / "metadata.db")
    adapter = DenyAdapter()
    orchestrator = RunOrchestrator(
        adapter=adapter,
        perception=WebPerceptionFrontend(),
        canonicalizer=Canonicalizer(),
        observation_repository=ObservationRepository(store),
        state_repository=StateRepository(store),
        transition_repository=TransitionRepository(store),
        trace_repository=TraceRepository(store),
        trace_step_repository=TraceStepRepository(store),
        event_log=JsonlEventLog(tmp_path / "events.jsonl"),
    )

    summary = orchestrator.run(
        TargetConfig(app_id="shop-mini", platform=Platform.WEB, max_actions=3, max_depth=3),
        run_id="run-deny",
    )

    assert summary.executed_actions == 1
    assert summary.discovered_states == 1
    assert adapter.closed is True

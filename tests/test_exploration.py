"""Exploration frontier and orchestrator tests."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from flowscope.canonicalization import Canonicalizer
from flowscope.exploration import DeterministicExplorer, ExplorationFrontier, ExplorationObjective
from flowscope.orchestrator import RunOrchestrator
from flowscope.perception import WebPerceptionFrontend
from flowscope.schemas.core import ActionType, AuthConfig, AuthMode, ConcreteAction, Element, Platform, RawObservation, TargetConfig
from flowscope.storage import (
    JsonlEventLog,
    ObservationRepository,
    SQLiteMetadataStore,
    StateRepository,
    TraceRepository,
    TraceStepRepository,
    TransitionRepository,
)


def test_frontier_prioritizes_shallow_then_novel_objectives() -> None:
    frontier = ExplorationFrontier()
    frontier.push(
        ExplorationObjective(
            objective_id="deep",
            state_id="state-1",
            target_element_id="#deep",
            action_type=ActionType.CLICK,
            depth=2,
            novelty_score=1.0,
            rationale="deep",
        )
    )
    frontier.push(
        ExplorationObjective(
            objective_id="shallow-low",
            state_id="state-1",
            target_element_id="#low",
            action_type=ActionType.CLICK,
            depth=1,
            novelty_score=0.2,
            rationale="low novelty",
        )
    )
    frontier.push(
        ExplorationObjective(
            objective_id="shallow-high",
            state_id="state-1",
            target_element_id="#high",
            action_type=ActionType.CLICK,
            depth=1,
            novelty_score=1.0,
            rationale="high novelty",
        )
    )

    first = frontier.pop()
    second = frontier.pop()
    third = frontier.pop()

    assert first is not None and first.objective_id == "shallow-high"
    assert second is not None and second.objective_id == "shallow-low"
    assert third is not None and third.objective_id == "deep"


def test_frontier_prioritizes_model_score_before_novelty_within_same_depth() -> None:
    frontier = ExplorationFrontier()
    frontier.push(
        ExplorationObjective(
            objective_id="novel-high",
            state_id="state-1",
            target_element_id="#novel",
            action_type=ActionType.CLICK,
            depth=1,
            novelty_score=0.9,
            model_score=0.2,
            rationale="novel but low information gain",
        )
    )
    frontier.push(
        ExplorationObjective(
            objective_id="model-high",
            state_id="state-1",
            target_element_id="#model",
            action_type=ActionType.CLICK,
            depth=1,
            novelty_score=0.3,
            model_score=0.9,
            rationale="high information gain",
        )
    )

    first = frontier.pop()
    second = frontier.pop()

    assert first is not None and first.objective_id == "model-high"
    assert second is not None and second.objective_id == "novel-high"


def test_explorer_prefers_guest_path_when_auth_is_optional() -> None:
    explorer = DeterministicExplorer(auth=AuthConfig(mode=AuthMode.OPTIONAL, prefer_guest_path=True))
    objectives = explorer.derive_objectives(
        state=Canonicalizer().canonicalize(
            WebPerceptionFrontend().perceive(
                RawObservation(
                    observation_id="obs-auth",
                    platform=Platform.WEB,
                    dom_html="<html><body><button>Continue as guest</button><button>Log in</button></body></html>",
                    url="https://example.test",
                    title="Auth",
                )
            ),
            state_id="state-auth",
        ),
        elements=[
            Element(
                element_id="#guest",
                platform=Platform.WEB,
                role="button",
                text="Continue as guest",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#guest",
            ),
            Element(
                element_id="#login",
                platform=Platform.WEB,
                role="button",
                text="Log in",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#login",
            ),
        ],
        depth=0,
    )

    assert objectives[0].target_element_id == "#guest"
    assert objectives[0].novelty_score > objectives[1].novelty_score


def test_explorer_generates_type_action_for_input_controls() -> None:
    explorer = DeterministicExplorer(exploration_inputs={"search": "openai"})
    objectives = explorer.derive_objectives(
        state=Canonicalizer().canonicalize(
            WebPerceptionFrontend().perceive(
                RawObservation(
                    observation_id="obs-input",
                    platform=Platform.WEB,
                    dom_html="<html><body><input id='search-box' /></body></html>",
                    url="https://example.test",
                    title="Search",
                )
            ),
            state_id="state-input",
        ),
        elements=[
            Element(
                element_id="#search-box",
                platform=Platform.WEB,
                role="input",
                text=None,
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#search-box",
            )
        ],
        depth=0,
    )

    assert len(objectives) == 1
    assert objectives[0].action_type is ActionType.TYPE
    assert objectives[0].value == "openai"


def test_explorer_uses_screen_model_to_prioritize_search_inputs() -> None:
    explorer = DeterministicExplorer(exploration_inputs={"search": "openai"})
    state = Canonicalizer().canonicalize(
        WebPerceptionFrontend().perceive(
            RawObservation(
                observation_id="obs-search",
                platform=Platform.WEB,
                dom_html="<html><body><main><h1>Search</h1><input id='search-box' /><button id='settings'>Settings</button></main></body></html>",
                url="https://example.test/search",
                title="Search",
            )
        ),
        state_id="state-search",
    )
    objectives = explorer.derive_objectives(
        state=state,
        elements=[
            Element(
                element_id="#search-box",
                platform=Platform.WEB,
                role="input",
                text="Search",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#search-box",
            ),
            Element(
                element_id="#settings",
                platform=Platform.WEB,
                role="button",
                text="Settings",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#settings",
            ),
        ],
        depth=0,
    )

    assert objectives[0].action_type is ActionType.TYPE
    assert objectives[0].objective_type == "seed_search_input"
    assert objectives[0].model_score >= objectives[1].model_score


@dataclass
class PageState:
    """Static page fixture."""

    html: str
    elements: list[Element]
    transitions: dict[str, str]


class FakeAdapter:
    """Minimal adapter for orchestrator tests."""

    def __init__(self, pages: dict[str, PageState], initial_page: str) -> None:
        self.pages = pages
        self.current_page = initial_page
        self.closed = False

    def launch(self, target: TargetConfig) -> None:
        self.current_page = self.current_page

    def goto(self, destination: str) -> None:
        self.current_page = destination

    def capture_observation(self, observation_id: str) -> RawObservation:
        page = self.pages[self.current_page]
        return RawObservation(
            observation_id=observation_id,
            platform=Platform.WEB,
            dom_html=page.html,
            url=f"https://example.test/{self.current_page}",
            title=self.current_page,
        )

    def list_interactable_handles(self) -> list[Element]:
        return self.pages[self.current_page].elements

    def execute(self, action: ConcreteAction) -> bool:
        if action.target_element_id is None:
            return False
        transition = self.pages[self.current_page].transitions.get(action.target_element_id)
        if transition is None:
            return False
        self.current_page = transition
        return True

    def recover(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


def make_test_pages() -> dict[str, PageState]:
    """Create a small deterministic graph of web pages."""

    home_html = """
    <html><body><main><h1>Home</h1><button id="search">Search</button></main></body></html>
    """
    results_html = """
    <html><body><main><h1>Results</h1><button id="detail">Open Detail</button></main></body></html>
    """
    detail_html = """
    <html><body><main><h1>Detail</h1><p>Booking confirmed successfully</p></main></body></html>
    """
    return {
        "home": PageState(
            html=home_html,
            elements=[
                Element(
                    element_id="#search",
                    platform=Platform.WEB,
                    role="button",
                    text="Search",
                    interactable=True,
                    visible=True,
                    enabled=True,
                    css_selector="#search",
                )
            ],
            transitions={"#search": "results"},
        ),
        "results": PageState(
            html=results_html,
            elements=[
                Element(
                    element_id="#detail",
                    platform=Platform.WEB,
                    role="button",
                    text="Open Detail",
                    interactable=True,
                    visible=True,
                    enabled=True,
                    css_selector="#detail",
                )
            ],
            transitions={"#detail": "detail"},
        ),
        "detail": PageState(html=detail_html, elements=[], transitions={}),
    }


def build_orchestrator(tmp_path: Path, adapter: FakeAdapter) -> RunOrchestrator:
    """Construct a test orchestrator with concrete storage."""

    store = SQLiteMetadataStore(tmp_path / "metadata.db")
    return RunOrchestrator(
        adapter=adapter,
        perception=WebPerceptionFrontend(),
        canonicalizer=Canonicalizer(),
        observation_repository=ObservationRepository(store),
        state_repository=StateRepository(store),
        transition_repository=TransitionRepository(store),
        trace_repository=TraceRepository(store),
        trace_step_repository=TraceStepRepository(store),
        event_log=JsonlEventLog(tmp_path / "events.jsonl"),
        explorer=DeterministicExplorer(),
    )


def test_run_orchestrator_stops_at_action_budget(tmp_path: Path) -> None:
    adapter = FakeAdapter(make_test_pages(), initial_page="home")
    orchestrator = build_orchestrator(tmp_path, adapter)

    summary = orchestrator.run(
        TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=1, max_depth=5),
        run_id="run-1",
    )

    assert summary.executed_actions == 1
    assert summary.discovered_states == 2
    assert adapter.closed is True


def test_run_orchestrator_exhausts_frontier_when_no_more_objectives(tmp_path: Path) -> None:
    adapter = FakeAdapter(make_test_pages(), initial_page="home")
    orchestrator = build_orchestrator(tmp_path, adapter)

    summary = orchestrator.run(
        TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=5, max_depth=5),
        run_id="run-2",
    )

    assert summary.frontier_exhausted is True
    assert summary.discovered_states == 3
    assert summary.executed_actions == 2


def test_run_orchestrator_skips_objectives_past_max_depth(tmp_path: Path) -> None:
    adapter = FakeAdapter(make_test_pages(), initial_page="home")
    orchestrator = build_orchestrator(tmp_path, adapter)

    summary = orchestrator.run(
        TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=5, max_depth=1),
        run_id="run-3",
    )

    assert summary.discovered_states == 2
    assert summary.executed_actions == 1


class SameStateAdapter(FakeAdapter):
    """Adapter that changes follow-up interactables without changing the canonical state."""

    def __init__(self) -> None:
        self.closed = False
        self.phase = 0

    def launch(self, target: TargetConfig) -> None:
        return None

    def capture_observation(self, observation_id: str) -> RawObservation:
        return RawObservation(
            observation_id=observation_id,
            platform=Platform.WEB,
            dom_html="<html><body><main><h1>Home</h1></main></body></html>",
            url="https://example.test/home",
            title="home",
        )

    def list_interactable_handles(self) -> list[Element]:
        if self.phase == 0:
            return [
                Element(
                    element_id="#open",
                    platform=Platform.WEB,
                    role="button",
                    text="Open",
                    interactable=True,
                    visible=True,
                    enabled=True,
                    css_selector="#open",
                )
            ]
        return [
            Element(
                element_id="#field",
                platform=Platform.WEB,
                role="input",
                text="Search",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#field",
            )
        ]

    def execute(self, action: ConcreteAction) -> bool:
        self.phase = 1
        return True

    def recover(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


def test_run_orchestrator_enqueues_follow_up_objectives_even_when_state_fingerprint_repeats(tmp_path: Path) -> None:
    adapter = SameStateAdapter()
    orchestrator = build_orchestrator(tmp_path, adapter)
    orchestrator.explorer = DeterministicExplorer(exploration_inputs={"search": "follow-up"})

    summary = orchestrator.run(
        TargetConfig(app_id="same-state", platform=Platform.WEB, max_actions=3, max_depth=3),
        run_id="same-state-run",
    )

    assert summary.executed_actions >= 2
    assert adapter.closed is True

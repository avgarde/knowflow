"""End-to-end runtime wiring tests."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from flowscope.runtime import FlowScopeRuntime
from flowscope.runtime.cli import main
from flowscope.schemas.core import ConcreteAction, Element, Platform, RawObservation, TargetConfig


@dataclass
class PageState:
    """Simple runtime page fixture."""

    html: str
    elements: list[Element]
    transitions: dict[str, str]


class FakeRuntimeAdapter:
    """Adapter fixture for full runtime execution."""

    def __init__(self, pages: dict[str, PageState], initial_page: str) -> None:
        self.pages = pages
        self.current_page = initial_page
        self.closed = False

    def launch(self, target: TargetConfig) -> None:
        return None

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


def make_pages() -> dict[str, PageState]:
    return {
        "home": PageState(
            html="<html><body><h1>Home</h1><button id='search'>Search</button></body></html>",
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
            html="<html><body><h1>Results</h1><button id='detail'>Detail</button></body></html>",
            elements=[
                Element(
                    element_id="#detail",
                    platform=Platform.WEB,
                    role="button",
                    text="Detail",
                    interactable=True,
                    visible=True,
                    enabled=True,
                    css_selector="#detail",
                )
            ],
            transitions={"#detail": "detail"},
        ),
        "detail": PageState(
            html="<html><body><h1>Detail</h1><p>Booking confirmed successfully</p></body></html>",
            elements=[],
            transitions={},
        ),
    }


def test_runtime_wires_modules_and_exports_bundle(tmp_path: Path) -> None:
    runtime = FlowScopeRuntime(tmp_path)
    adapter = FakeRuntimeAdapter(make_pages(), initial_page="home")
    target = TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=5, max_depth=5)

    result = runtime.run_target(target, run_id="runtime-test", adapter_override=adapter)

    exported = json.loads(result.export_path.read_text(encoding="utf-8"))

    assert result.flow_count >= 1
    assert result.discovered_states == 3
    assert exported["run_id"] == "runtime-test"
    assert exported["flows"]
    assert exported["flows"][0]["annotations"]
    assert adapter.closed is True


def test_runtime_builds_unique_run_ids_from_prefix(tmp_path: Path) -> None:
    runtime = FlowScopeRuntime(tmp_path)
    target = TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=1, max_depth=1)

    first = runtime.build_run_id(target=target, run_prefix="smoke")
    second = runtime.build_run_id(target=target, run_prefix="smoke")

    assert first.startswith("smoke-")
    assert second.startswith("smoke-")
    assert first != second


def test_report_cli_summarizes_export_bundle(tmp_path: Path, capsys) -> None:
    runtime = FlowScopeRuntime(tmp_path)
    adapter = FakeRuntimeAdapter(make_pages(), initial_page="home")
    target = TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=5, max_depth=5)
    result = runtime.run_target(target, run_prefix="report-cli", adapter_override=adapter)

    exit_code = main(["report", str(result.export_path)])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "run_id:" in output
    assert "states:" in output
    assert "plausible_flows:" in output


def test_flows_cli_renders_named_flow_summaries(tmp_path: Path, capsys) -> None:
    runtime = FlowScopeRuntime(tmp_path)
    adapter = FakeRuntimeAdapter(make_pages(), initial_page="home")
    target = TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=5, max_depth=5)
    result = runtime.run_target(target, run_prefix="flows-cli", adapter_override=adapter)

    exit_code = main(["flows", str(result.export_path), "--top", "1"])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Flow 1:" in output
    assert "achieved_goal:" in output
    assert "states:" in output
    assert "transitions:" in output


def test_flows_cli_renders_dot_output(tmp_path: Path, capsys) -> None:
    runtime = FlowScopeRuntime(tmp_path)
    adapter = FakeRuntimeAdapter(make_pages(), initial_page="home")
    target = TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=5, max_depth=5)
    result = runtime.run_target(target, run_prefix="flows-dot", adapter_override=adapter)

    exit_code = main(["flows", str(result.export_path), "--top", "1", "--format", "dot"])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "digraph flows" in output
    assert "cluster_flow_1" in output


def test_model_cli_renders_inferred_app_model(tmp_path: Path, capsys) -> None:
    runtime = FlowScopeRuntime(tmp_path)
    adapter = FakeRuntimeAdapter(make_pages(), initial_page="home")
    target = TargetConfig(app_id="travel-mini", platform=Platform.WEB, max_actions=5, max_depth=5)
    result = runtime.run_target(target, run_prefix="model-cli", adapter_override=adapter)

    exit_code = main(["model", str(result.export_path)])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Screens:" in output
    assert "Transitions:" in output
    assert "Sections:" in output

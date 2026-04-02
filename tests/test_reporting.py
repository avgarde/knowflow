"""Run reporting tests."""

from __future__ import annotations

from pathlib import Path

from flowscope.runtime.reporting import (
    build_app_model_report,
    build_coverage_report,
    build_flow_report_items,
    format_app_model_report,
    format_coverage_report,
    format_flow_report,
    format_flow_report_dot,
    load_export_bundle,
)
from flowscope.schemas.core import Flow, MeaningfulnessScore, Platform, RawObservation, TargetConfig, Trace, Transition
from flowscope.schemas.core import CanonicalState
from flowscope.schemas.export import ExportBundle


def make_bundle() -> ExportBundle:
    return ExportBundle(
        run_id="report-run",
        target=TargetConfig(app_id="travel-mini", platform=Platform.WEB),
        observations=[
            RawObservation(observation_id="report-run:observation:0", platform=Platform.WEB, url="https://example.test"),
            RawObservation(observation_id="report-run:observation:1", platform=Platform.WEB, url="https://example.test/results"),
            RawObservation(observation_id="report-run:observation:2", platform=Platform.WEB, url="https://example.test/detail"),
        ],
        states=[
            CanonicalState(state_id="report-run:state:0", fingerprint="fp-0", semantic_summary="Home"),
            CanonicalState(state_id="report-run:state:1", fingerprint="fp-1", semantic_summary="Results"),
            CanonicalState(state_id="report-run:state:2", fingerprint="fp-1", semantic_summary="Results revisit"),
        ],
        transitions=[
            Transition(
                transition_id="report-run:transition:1",
                from_state_id="report-run:state:0",
                to_state_id="report-run:state:1",
                action_id="report-run:action:1",
                action_summary="Click Search",
                success=True,
            ),
            Transition(
                transition_id="report-run:transition:2",
                from_state_id="report-run:state:1",
                to_state_id="report-run:state:2",
                action_id="report-run:action:2",
                action_summary="Open Result",
                success=True,
            ),
        ],
        traces=[
            Trace(
                trace_id="report-run:trace",
                target_app_id="travel-mini",
                step_ids=["report-run:step:0", "report-run:step:1", "report-run:step:2"],
            )
        ],
        flows=[
            Flow(
                flow_id="report-run:flow:0",
                name="Home To Results",
                achieved_goal="Reach a results view",
                step_ids=["report-run:step:0", "report-run:step:1"],
                state_ids=["report-run:state:0", "report-run:state:1"],
                transition_ids=["report-run:transition:1"],
                score=0.8,
                score_breakdown=MeaningfulnessScore(overall=0.8, plausibility=0.9),
            ),
            Flow(
                flow_id="report-run:flow:1",
                name="Results To Revisit",
                achieved_goal="Navigate to Results Revisit",
                step_ids=["report-run:step:1", "report-run:step:2"],
                state_ids=["report-run:state:1", "report-run:state:2"],
                transition_ids=["report-run:transition:2"],
                score=0.4,
                score_breakdown=MeaningfulnessScore(overall=0.4, plausibility=0.3),
            ),
        ],
    )


def test_reporting_builds_coverage_metrics() -> None:
    report = build_coverage_report(make_bundle(), plausible_threshold=0.6)

    assert report.run_id == "report-run"
    assert report.states == 3
    assert report.transitions == 2
    assert report.max_observed_depth == 2
    assert report.plausible_flows == 1
    assert report.plausible_flow_ratio == 0.5


def test_reporting_loads_and_formats_bundle(tmp_path: Path) -> None:
    path = tmp_path / "report.json"
    bundle = make_bundle()
    path.write_text(bundle.model_dump_json(indent=2), encoding="utf-8")

    loaded = load_export_bundle(path)
    report = build_coverage_report(loaded)
    formatted = format_coverage_report(report)

    assert loaded.run_id == "report-run"
    assert "run_id: report-run" in formatted
    assert "plausible_flows: 1" in formatted


def test_reporting_builds_and_formats_flow_items() -> None:
    bundle = make_bundle()

    items = build_flow_report_items(bundle, min_score=0.5)
    formatted = format_flow_report(items, top=1)

    assert len(items) == 1
    assert items[0].name == "Home To Results"
    assert "Flow 1: Home To Results" in formatted
    assert "achieved_goal: Reach a results view" in formatted
    assert "states: Home -> Results" in formatted
    assert "transitions: Click Search" in formatted


def test_reporting_formats_flow_items_as_dot() -> None:
    bundle = make_bundle()
    items = build_flow_report_items(bundle, min_score=0.5)

    formatted = format_flow_report_dot(items, top=1)

    assert "digraph flows" in formatted
    assert 'label="Home To Results"' in formatted
    assert 'label="Home"' in formatted
    assert 'label="Click Search"' in formatted


def test_reporting_formats_app_model() -> None:
    bundle = make_bundle()
    report = build_app_model_report(bundle)
    formatted = format_app_model_report(report)

    assert "Screens:" in formatted
    assert "Sections:" in formatted
    assert "Home [home]" in formatted

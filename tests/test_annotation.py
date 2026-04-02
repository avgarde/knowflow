"""Annotation agent tests."""

from flowscope.annotation import BaselineAnnotationAgent, LLMStubAnnotationAgent
from flowscope.schemas.core import Flow


def test_baseline_annotator_emits_evidence_backed_annotation() -> None:
    agent = BaselineAnnotationAgent()
    flow = Flow(
        flow_id="flow-1",
        name="Home To Detail",
        intent="navigate from home to detail",
        achieved_goal="Open a detail view",
        step_ids=["s1", "s2", "s3"],
        state_ids=["home", "results", "detail"],
        transition_ids=["t1", "t2"],
        score=0.8,
        evidence_refs=["obs-1", "obs-2", "obs-3"],
    )

    annotation = agent.annotate(flow)

    assert annotation.flow_id == "flow-1"
    assert annotation.title == "Home To Detail"
    assert annotation.evidence_refs == ["obs-1", "obs-2", "obs-3"]


def test_llm_stub_falls_back_cleanly_when_disabled() -> None:
    agent = LLMStubAnnotationAgent(enabled=False)
    flow = Flow(
        flow_id="flow-2",
        name="Flow Two",
        achieved_goal="Navigate to state 2",
        step_ids=["s1", "s2"],
        state_ids=["state-1", "state-2"],
        transition_ids=["t1"],
        score=0.6,
        evidence_refs=["obs-1", "obs-2"],
    )

    annotation = agent.annotate(flow)

    assert annotation.annotation_id == "flow-2:annotation:baseline"
    assert "Generated via stubbed LLM path." not in annotation.description


def test_llm_stub_can_mark_stubbed_annotation_path() -> None:
    agent = LLMStubAnnotationAgent(enabled=True)
    flow = Flow(
        flow_id="flow-3",
        name="Flow Three",
        achieved_goal="Navigate to state 3",
        step_ids=["s1", "s2"],
        state_ids=["state-1", "state-2"],
        transition_ids=["t1"],
        score=0.6,
        evidence_refs=["obs-1", "obs-2"],
    )

    annotation = agent.annotate(flow)

    assert annotation.annotation_id == "flow-3:annotation:llm-stub"
    assert "Generated via stubbed LLM path." in annotation.description

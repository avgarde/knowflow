"""Meaningfulness ranking tests."""

from flowscope.ranking import MeaningfulnessRanker, RankingWeights
from flowscope.schemas.core import Flow


def test_ranker_orders_more_complete_flows_higher() -> None:
    ranker = MeaningfulnessRanker()
    low = Flow(
        flow_id="flow-low",
        name="Low Flow",
        achieved_goal="Navigate to low",
        step_ids=["s1"],
        state_ids=["state-1"],
        score=0.0,
        evidence_refs=["obs-1"],
    )
    mid = Flow(
        flow_id="flow-mid",
        name="Mid Flow",
        achieved_goal="Navigate to mid",
        step_ids=["s1", "s2"],
        state_ids=["state-1", "state-2"],
        transition_ids=["t1"],
        score=0.0,
        evidence_refs=["obs-1", "obs-2"],
    )
    high = Flow(
        flow_id="flow-high",
        name="High Flow",
        achieved_goal="Navigate to high",
        step_ids=["s1", "s2", "s3"],
        state_ids=["state-1", "state-2", "state-3"],
        transition_ids=["t1", "t2"],
        score=0.0,
        evidence_refs=["obs-1", "obs-2", "obs-3"],
    )

    ranked = ranker.rank([mid, low, high])

    assert [flow.flow_id for flow in ranked] == ["flow-high", "flow-mid", "flow-low"]


def test_ranker_penalizes_repetition_and_emits_breakdown() -> None:
    ranker = MeaningfulnessRanker(RankingWeights(novelty_penalty_weight=0.2))
    repetitive = Flow(
        flow_id="flow-repeat",
        name="Repeat Flow",
        achieved_goal="Navigate to repeat",
        step_ids=["s1", "s2", "s2", "s3"],
        state_ids=["state-1", "state-2", "state-2", "state-3"],
        transition_ids=["t1", "t2", "t3"],
        score=0.0,
        evidence_refs=["obs-1", "obs-2", "obs-3", "obs-4"],
    )

    scored = ranker.score_flow(repetitive)

    assert scored.score_breakdown is not None
    assert scored.score_breakdown.novelty_penalty > 0
    assert "Repeated steps reduced novelty" in scored.score_breakdown.notes

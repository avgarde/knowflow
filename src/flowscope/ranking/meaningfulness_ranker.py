"""Deterministic meaningfulness ranking."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from flowscope.schemas.core import Flow, MeaningfulnessScore


class RankingWeights(BaseModel):
    """Configurable weights for meaningfulness ranking."""

    model_config = ConfigDict(extra="forbid", strict=True)

    coherence: float = Field(default=0.3, ge=0.0)
    goal_progress: float = Field(default=0.25, ge=0.0)
    outcome: float = Field(default=0.2, ge=0.0)
    plausibility: float = Field(default=0.15, ge=0.0)
    efficiency: float = Field(default=0.1, ge=0.0)
    novelty_penalty_weight: float = Field(default=0.1, ge=0.0)


class MeaningfulnessRanker:
    """Assigns explicit score breakdowns and ranks flows deterministically."""

    def __init__(self, weights: RankingWeights | None = None) -> None:
        self.weights = weights or RankingWeights()

    def rank(self, flows: list[Flow]) -> list[Flow]:
        """Return flows sorted by descending meaningfulness."""

        ranked = [self.score_flow(flow) for flow in flows]
        return sorted(ranked, key=lambda flow: (-flow.score, flow.flow_id))

    def score_flow(self, flow: Flow) -> Flow:
        """Attach a weighted score breakdown to a flow."""

        step_count = len(flow.step_ids)
        evidence_count = len(flow.evidence_refs)
        unique_steps = len(set(flow.step_ids))
        coherence = round(min(1.0, unique_steps / max(1, step_count)), 3)
        goal_progress = round(min(1.0, max(0, step_count - 1) / 4), 3)
        outcome = round(1.0 if evidence_count >= step_count and step_count >= 2 else evidence_count / max(1, step_count), 3)
        plausibility = round(min(1.0, 0.4 + (0.15 * unique_steps)), 3)
        efficiency = round(min(1.0, unique_steps / max(1, step_count)), 3)
        novelty_penalty = round(max(0.0, (step_count - unique_steps) / max(1, step_count)), 3)

        weighted = (
            (self.weights.coherence * coherence)
            + (self.weights.goal_progress * goal_progress)
            + (self.weights.outcome * outcome)
            + (self.weights.plausibility * plausibility)
            + (self.weights.efficiency * efficiency)
            - (self.weights.novelty_penalty_weight * novelty_penalty)
        )
        overall = round(max(0.0, min(1.0, weighted)), 3)
        notes = []
        if novelty_penalty > 0:
            notes.append("Repeated steps reduced novelty")
        if step_count <= 1:
            notes.append("Single-step flow has limited value")

        breakdown = MeaningfulnessScore(
            overall=overall,
            coherence=coherence,
            goal_progress=goal_progress,
            outcome=outcome,
            plausibility=plausibility,
            efficiency=efficiency,
            novelty_penalty=novelty_penalty,
            notes=notes,
        )
        return flow.model_copy(update={"score": overall, "score_breakdown": breakdown})

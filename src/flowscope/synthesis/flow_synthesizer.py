"""Deterministic flow synthesis from persisted traces."""

from __future__ import annotations

from collections import defaultdict

from flowscope.schemas.core import Flow, Trace
from flowscope.synthesis.segmentation import FlowSegment, collapse_oscillation, segment_trace, variant_key
from flowscope.traces import TraceService


class FlowSynthesizer:
    """Synthesizes candidate flows from trace steps using deterministic heuristics."""

    def __init__(self, *, trace_service: TraceService) -> None:
        self.trace_service = trace_service

    def synthesize(self, trace: Trace) -> list[Flow]:
        """Generate candidate flows for a trace."""

        ordered = self.trace_service.ordered_steps(trace.trace_id)
        collapsed = collapse_oscillation(ordered)
        segments = segment_trace(trace.trace_id, collapsed)
        grouped = self._group_variants(segments)

        flows: list[Flow] = []
        for index, segment in enumerate(grouped):
            name = self._name_for(segment)
            intent = self._infer_intent(segment)
            achieved_goal = self._infer_achievement(segment)
            flows.append(
                Flow(
                    flow_id=f"{trace.trace_id}:flow:{index}",
                    name=name,
                    intent=intent,
                    achieved_goal=achieved_goal,
                    step_ids=segment.step_ids,
                    state_ids=segment.state_ids,
                    transition_ids=segment.transition_ids,
                    score=self._baseline_score(segment),
                    evidence_refs=segment.evidence_refs,
                )
            )
        return flows

    def extract_subflow_hooks(self, trace: Trace) -> list[str]:
        """Return hook identifiers for future subflow extraction."""

        ordered = self.trace_service.ordered_steps(trace.trace_id)
        collapsed = collapse_oscillation(ordered)
        segments = segment_trace(trace.trace_id, collapsed)
        return [f"{segment.segment_id}:subflow-hook" for segment in segments if len(segment.step_ids) >= 3]

    def _group_variants(self, segments: list[FlowSegment]) -> list[FlowSegment]:
        grouped: dict[str, list[FlowSegment]] = defaultdict(list)
        for segment in segments:
            grouped[variant_key(segment)].append(segment)

        retained: list[FlowSegment] = []
        for key in sorted(grouped):
            candidates = sorted(grouped[key], key=lambda segment: (len(segment.step_ids), segment.segment_id))
            retained.append(candidates[0])
        return retained

    def _infer_intent(self, segment: FlowSegment) -> str:
        return f"Navigate from {segment.start_state_id} to {segment.end_state_id}"

    def _name_for(self, segment: FlowSegment) -> str:
        start = self._humanize_state_id(segment.start_state_id)
        end = self._humanize_state_id(segment.end_state_id)
        if start == end:
            return f"Explore {end}"
        return f"{start} to {end}"

    def _infer_achievement(self, segment: FlowSegment) -> str:
        end = self._humanize_state_id(segment.end_state_id).lower()
        if any(token in end for token in ("confirm", "success", "complete", "done")):
            return "Reach a successful completion state"
        if "result" in end:
            return "Reach a results view"
        if any(token in end for token in ("detail", "article", "item", "video")):
            return "Open a detail view"
        if any(token in end for token in ("settings", "preferences", "account")):
            return "Reach a settings or account area"
        if any(token in end for token in ("search", "find")):
            return "Reach a search experience"
        return f"Navigate to {self._humanize_state_id(segment.end_state_id)}"

    def _baseline_score(self, segment: FlowSegment) -> float:
        unique_states = len(set(segment.state_ids))
        if unique_states <= 1:
            return 0.1
        return round(min(1.0, 0.4 + (0.15 * unique_states) + (0.05 * len(segment.step_ids))), 3)

    def _humanize_state_id(self, state_id: str) -> str:
        leaf = state_id.split(":")[-1]
        return leaf.replace("_", " ").replace("-", " ").strip().title() or state_id

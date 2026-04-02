"""Deterministic baseline flow annotator."""

from __future__ import annotations

from flowscope.schemas.core import Flow, FlowAnnotation


class BaselineAnnotationAgent:
    """Creates evidence-backed annotations without external providers."""

    def annotate(self, flow: Flow) -> FlowAnnotation:
        """Generate a baseline annotation from the flow's existing metadata."""

        title = self._title_for(flow)
        description = self._description_for(flow)
        prerequisites = ["Replay artifacts available"] if flow.evidence_refs else []
        return FlowAnnotation(
            annotation_id=f"{flow.flow_id}:annotation:baseline",
            flow_id=flow.flow_id,
            title=title,
            description=description,
            intent=flow.intent,
            prerequisites=prerequisites,
            evidence_refs=list(flow.evidence_refs),
        )

    def _title_for(self, flow: Flow) -> str:
        if flow.name:
            return flow.name
        if flow.intent:
            return flow.intent[:1].upper() + flow.intent[1:]
        return f"Flow {flow.flow_id}"

    def _description_for(self, flow: Flow) -> str:
        step_count = len(flow.step_ids)
        evidence_count = len(flow.evidence_refs)
        prefix = ""
        if flow.achieved_goal:
            prefix = f"Likely achieves: {flow.achieved_goal}. "
        return prefix + (
            f"Contains {step_count} steps with {evidence_count} evidence reference"
            f"{'' if evidence_count == 1 else 's'}."
        )

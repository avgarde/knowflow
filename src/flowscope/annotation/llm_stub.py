"""Optional LLM annotator stub with deterministic fallback."""

from __future__ import annotations

from flowscope.annotation.baseline import BaselineAnnotationAgent
from flowscope.schemas.core import Flow, FlowAnnotation


class LLMStubAnnotationAgent:
    """Stub annotator that falls back to the baseline implementation."""

    def __init__(self, *, enabled: bool = False) -> None:
        self.enabled = enabled
        self.fallback = BaselineAnnotationAgent()

    def annotate(self, flow: Flow) -> FlowAnnotation:
        """Return an annotation, falling back when no provider is configured."""

        annotation = self.fallback.annotate(flow)
        if self.enabled:
            return annotation.model_copy(
                update={
                    "annotation_id": f"{flow.flow_id}:annotation:llm-stub",
                    "description": f"{annotation.description} Generated via stubbed LLM path.",
                }
            )
        return annotation

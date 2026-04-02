"""Annotation interfaces."""

from __future__ import annotations

from typing import Protocol

from flowscope.schemas.core import Flow, FlowAnnotation


class AnnotationAgent(Protocol):
    """Interface for evidence-backed flow annotation."""

    def annotate(self, flow: Flow) -> FlowAnnotation:
        """Produce an annotation for a synthesized flow."""

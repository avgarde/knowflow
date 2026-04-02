"""Deterministic web perception frontend."""

from __future__ import annotations

from flowscope.perception.web.extractors import HtmlSignalParser
from flowscope.schemas.core import PerceivedState, Platform, RawObservation


class WebPerceptionFrontend:
    """Transforms web observations into normalized perceived states."""

    def perceive(self, observation: RawObservation) -> PerceivedState:
        """Build a perceived state using deterministic HTML heuristics."""

        if observation.platform is not Platform.WEB:
            raise ValueError("WebPerceptionFrontend only supports web observations")
        if observation.dom_html is None:
            raise ValueError("Web observations require DOM HTML for perception")

        parser = HtmlSignalParser()
        parser.feed(observation.dom_html)

        return PerceivedState(
            raw_state_id=observation.observation_id,
            platform=Platform.WEB,
            visible_text=parser.visible_text,
            elements=parser.elements,
            forms_detected=parser.forms_detected,
            nav_regions=parser.nav_regions,
            dialogs_detected=parser.dialogs_detected,
            outcome_signals=parser.outcome_signals,
        )

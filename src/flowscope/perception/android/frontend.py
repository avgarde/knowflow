"""Deterministic Android perception frontend."""

from __future__ import annotations

from flowscope.perception.android.extractors import AndroidXmlExtractor
from flowscope.schemas.core import PerceivedState, Platform, RawObservation


class AndroidPerceptionFrontend:
    """Transforms Android observations into normalized perceived states."""

    def perceive(self, observation: RawObservation) -> PerceivedState:
        """Build a perceived state using deterministic XML heuristics."""

        if observation.platform is not Platform.ANDROID:
            raise ValueError("AndroidPerceptionFrontend only supports android observations")
        if observation.view_hierarchy_xml is None:
            raise ValueError("Android observations require view hierarchy XML for perception")

        extractor = AndroidXmlExtractor(observation.view_hierarchy_xml)
        extractor.extract()

        nav_regions = list(extractor.nav_regions)
        if extractor.webview_detected and "webview" not in nav_regions:
            nav_regions.append("webview")

        return PerceivedState(
            raw_state_id=observation.observation_id,
            platform=Platform.ANDROID,
            visible_text=extractor.visible_text,
            elements=extractor.elements,
            forms_detected=extractor.forms_detected,
            nav_regions=nav_regions,
            dialogs_detected=extractor.dialogs_detected,
            outcome_signals=extractor.outcome_signals,
        )

"""Fixture-based tests for deterministic Android perception."""

from flowscope.perception import AndroidPerceptionFrontend
from flowscope.schemas.core import Platform, RawObservation

ANDROID_XML = """
<hierarchy>
  <node class="android.widget.FrameLayout" resource-id="root" displayed="true">
    <node class="android.widget.TextView" text="Travel Search" displayed="true" />
    <node class="android.widget.EditText" resource-id="input_origin" text="Origin" clickable="true" focusable="true" displayed="true" />
    <node class="android.widget.Button" resource-id="search_button" text="Search" clickable="true" displayed="true" />
    <node class="com.google.android.material.bottomnavigation.BottomNavigationView" text="Bottom Navigation" displayed="true" />
    <node class="android.app.Dialog" text="Allow location permission while using the app" displayed="true" />
    <node class="android.webkit.WebView" text="" displayed="true" />
    <node class="android.widget.TextView" text="Settings saved successfully" displayed="true" />
  </node>
</hierarchy>
"""


def test_android_perception_extracts_elements_and_visible_text() -> None:
    frontend = AndroidPerceptionFrontend()
    observation = RawObservation(
        observation_id="obs-1",
        platform=Platform.ANDROID,
        view_hierarchy_xml=ANDROID_XML,
    )

    perceived = frontend.perceive(observation)

    assert perceived.raw_state_id == "obs-1"
    assert "Travel Search" in perceived.visible_text
    assert any(element.resource_id == "search_button" for element in perceived.elements)
    assert any(element.interactable for element in perceived.elements)
    origin = next(element for element in perceived.elements if element.resource_id == "input_origin")
    assert origin.metadata["class"] == "android.widget.EditText"


def test_android_perception_detects_forms_nav_dialogs_outcomes_and_webview() -> None:
    frontend = AndroidPerceptionFrontend()
    observation = RawObservation(
        observation_id="obs-2",
        platform=Platform.ANDROID,
        view_hierarchy_xml=ANDROID_XML,
    )

    perceived = frontend.perceive(observation)

    assert "input_origin" in perceived.forms_detected
    assert "Bottom Navigation" in perceived.nav_regions
    assert "webview" in perceived.nav_regions
    assert any("permission" in dialog.lower() for dialog in perceived.dialogs_detected)
    assert perceived.outcome_signals == ["Settings saved successfully"]


def test_android_perception_requires_android_observation_with_xml() -> None:
    frontend = AndroidPerceptionFrontend()

    try:
        frontend.perceive(
            RawObservation(
                observation_id="obs-3",
                platform=Platform.WEB,
                dom_html="<html></html>",
            )
        )
    except ValueError as exc:
        assert "android observations" in str(exc).lower()
    else:
        raise AssertionError("Expected android frontend to reject non-android observations")

    try:
        frontend.perceive(RawObservation(observation_id="obs-4", platform=Platform.ANDROID))
    except ValueError as exc:
        assert "view hierarchy xml" in str(exc).lower()
    else:
        raise AssertionError("Expected android frontend to reject missing XML")

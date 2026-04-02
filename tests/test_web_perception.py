"""Fixture-based tests for deterministic web perception."""

from pydantic import ValidationError

from flowscope.perception import WebPerceptionFrontend
from flowscope.schemas.core import Platform, RawObservation

HTML_FIXTURE = """
<html>
  <body>
    <nav aria-label="Primary Navigation">
      <a id="home-link" href="/home">Home</a>
      <a href="/settings">Settings</a>
    </nav>
    <main>
      <h1>Travel Search</h1>
      <form id="search-form" aria-label="Flight Search">
        <label for="origin">Origin</label>
        <input id="origin" name="origin" />
        <label for="destination">Destination</label>
        <input id="destination" name="destination" />
        <button id="submit-search">Search Flights</button>
      </form>
      <div role="dialog" aria-label="Save Confirmation">
        Settings saved successfully
      </div>
    </main>
  </body>
</html>
"""


def test_web_perception_extracts_elements_and_text() -> None:
    frontend = WebPerceptionFrontend()
    observation = RawObservation(
        observation_id="obs-1",
        platform=Platform.WEB,
        dom_html=HTML_FIXTURE,
        url="https://example.test/search",
    )

    perceived = frontend.perceive(observation)

    assert perceived.raw_state_id == "obs-1"
    assert "Travel Search" in perceived.visible_text
    assert any(element.element_id == "#submit-search" for element in perceived.elements)
    assert any(element.role == "button" for element in perceived.elements)
    origin = next(element for element in perceived.elements if element.element_id == "#origin")
    assert origin.metadata["name"] == "origin"


def test_web_perception_detects_forms_nav_dialogs_and_outcomes() -> None:
    frontend = WebPerceptionFrontend()
    observation = RawObservation(
        observation_id="obs-2",
        platform=Platform.WEB,
        dom_html=HTML_FIXTURE,
    )

    perceived = frontend.perceive(observation)

    assert perceived.forms_detected == ["Flight Search"]
    assert perceived.nav_regions == ["Primary Navigation"]
    assert perceived.dialogs_detected == ["Save Confirmation"]
    assert perceived.outcome_signals == ["Settings saved successfully"]


def test_web_perception_requires_web_observation_with_dom_html() -> None:
    frontend = WebPerceptionFrontend()

    try:
        frontend.perceive(
            RawObservation(
                observation_id="obs-3",
                platform=Platform.ANDROID,
                view_hierarchy_xml="<root />",
            )
        )
    except ValueError as exc:
        assert "web observations" in str(exc).lower()
    else:
        raise AssertionError("Expected web frontend to reject non-web observations")

    try:
        frontend.perceive(RawObservation(observation_id="obs-4", platform=Platform.WEB))
    except ValueError as exc:
        assert "dom html" in str(exc).lower()
    else:
        raise AssertionError("Expected web frontend to reject missing DOM HTML")

"""Canonicalization tests for equivalent and non-equivalent states."""

from flowscope.canonicalization import CanonicalizationConfig, Canonicalizer
from flowscope.schemas.core import Element, PerceivedState, Platform


def make_state(
    raw_state_id: str,
    *,
    visible_text: list[str],
    button_text: str,
    forms: list[str] | None = None,
    dialogs: list[str] | None = None,
    outcomes: list[str] | None = None,
) -> PerceivedState:
    """Build a small perceived state fixture."""

    return PerceivedState(
        raw_state_id=raw_state_id,
        platform=Platform.WEB,
        visible_text=visible_text,
        forms_detected=forms or [],
        nav_regions=[],
        dialogs_detected=dialogs or [],
        outcome_signals=outcomes or [],
        elements=[
            Element(
                element_id=f"#{raw_state_id}-button",
                platform=Platform.WEB,
                role="button",
                text=button_text,
                interactable=True,
                visible=True,
                enabled=True,
                css_selector=f"#{raw_state_id}-button",
            )
        ],
    )


def test_canonicalizer_produces_stable_fingerprint_for_equivalent_states() -> None:
    canonicalizer = Canonicalizer()
    first = make_state("obs-1", visible_text=["Travel Search"], button_text="Search Flights", forms=["Flight Search"])
    second = make_state("obs-2", visible_text=["travel   search"], button_text="Search Flights", forms=["flight search"])

    left = canonicalizer.canonicalize(first, state_id="state-1")
    right = canonicalizer.canonicalize(second, state_id="state-2")

    assert left.fingerprint == right.fingerprint
    assert left.structural_signature == right.structural_signature


def test_canonicalizer_scores_equivalent_states_above_threshold() -> None:
    canonicalizer = Canonicalizer(CanonicalizationConfig(equivalence_threshold=0.85))
    first = make_state("obs-1", visible_text=["Travel Search"], button_text="Search Flights", forms=["Flight Search"])
    second = make_state("obs-2", visible_text=["Travel Search"], button_text="Search Flights", forms=["Flight Search"])

    score = canonicalizer.equivalence_score(first, second)

    assert score >= 0.85
    assert canonicalizer.are_equivalent(first, second) is True


def test_canonicalizer_keeps_non_equivalent_states_apart() -> None:
    canonicalizer = Canonicalizer()
    search = make_state("obs-1", visible_text=["Travel Search"], button_text="Search Flights", forms=["Flight Search"])
    confirmation = make_state(
        "obs-2",
        visible_text=["Booking Confirmed"],
        button_text="Return Home",
        dialogs=["Confirmation"],
        outcomes=["Booking confirmed successfully"],
    )

    score = canonicalizer.equivalence_score(search, confirmation)

    assert score < canonicalizer.config.equivalence_threshold
    assert canonicalizer.are_equivalent(search, confirmation) is False


def test_scroll_variant_hook_changes_viewport_marker_behavior() -> None:
    strict = Canonicalizer(CanonicalizationConfig(allow_scroll_variant_merge=False))
    mergeable = Canonicalizer(CanonicalizationConfig(allow_scroll_variant_merge=True))
    state = make_state(
        "obs-1",
        visible_text=["Result 1", "Result 2", "Result 3"],
        button_text="Open Detail",
    )

    strict_state = strict.canonicalize(state, state_id="strict-state")
    mergeable_state = mergeable.canonicalize(state, state_id="mergeable-state")

    assert strict_state.structural_signature is not None
    assert mergeable_state.structural_signature is not None
    assert "viewport:text-count-3" in strict_state.structural_signature
    assert "viewport:any" in mergeable_state.structural_signature


def test_canonicalizer_labels_confirmation_states_readably() -> None:
    canonicalizer = Canonicalizer()
    confirmation = make_state(
        "obs-confirm",
        visible_text=["Booking Confirmed", "Your trip is ready"],
        button_text="Return Home",
        outcomes=["Booking confirmed successfully"],
    )

    state = canonicalizer.canonicalize(confirmation, state_id="state-confirm")

    assert "Confirmation" in state.semantic_summary


def test_canonicalizer_labels_permission_prompts_readably() -> None:
    canonicalizer = Canonicalizer()
    prompt = make_state(
        "obs-permission",
        visible_text=["Allow notifications?", "Stay informed"],
        button_text="Allow",
        dialogs=["System dialog"],
    )

    state = canonicalizer.canonicalize(prompt, state_id="state-permission")

    assert state.semantic_summary == "Permission Prompt"


def test_canonicalizer_labels_search_results_readably() -> None:
    canonicalizer = Canonicalizer()
    results = make_state(
        "obs-results",
        visible_text=["Search results", "OpenAI", "About 10,000 results"],
        button_text="Open Result",
    )

    state = canonicalizer.canonicalize(results, state_id="state-results")

    assert state.semantic_summary == "Search Results"


def test_canonicalizer_prefers_search_form_over_incidental_settings_text() -> None:
    canonicalizer = Canonicalizer()
    state = PerceivedState(
        raw_state_id="obs-search-form",
        platform=Platform.WEB,
        visible_text=["Search", "Settings"],
        forms_detected=[],
        nav_regions=[],
        dialogs_detected=[],
        outcome_signals=[],
        elements=[
            Element(
                element_id="#search-box",
                platform=Platform.WEB,
                role="input",
                text="Search",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#search-box",
            ),
            Element(
                element_id="#settings",
                platform=Platform.WEB,
                role="button",
                text="Settings",
                interactable=True,
                visible=True,
                enabled=True,
                css_selector="#settings",
            ),
        ],
    )

    canonical = canonicalizer.canonicalize(state, state_id="state-search-form")

    assert canonical.semantic_summary in {"Search Form", "Search Screen"}

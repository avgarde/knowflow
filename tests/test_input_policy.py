"""Input policy tests."""

from flowscope.exploration import InputPolicy, InputSemanticCategory
from flowscope.schemas.core import Element, InputMode, Platform, TargetConfig


def make_element(
    *,
    element_id: str,
    role: str,
    text: str | None = None,
    metadata: dict[str, str] | None = None,
) -> Element:
    return Element(
        element_id=element_id,
        platform=Platform.WEB,
        role=role,
        text=text,
        interactable=True,
        visible=True,
        enabled=True,
        css_selector=element_id,
        metadata=metadata or {},
    )


def test_input_policy_classifies_browser_address_fields_as_url() -> None:
    target = TargetConfig(app_id="Chrome", platform=Platform.ANDROID)
    policy = InputPolicy(target)
    element = make_element(
        element_id="#omnibox",
        role="input",
        metadata={"placeholder": "Search or type web address", "input_type": "text"},
    )

    generated = policy.generate(element)

    assert generated is not None
    assert generated.category is InputSemanticCategory.URL
    assert generated.value == "https://example.com"


def test_input_policy_generates_contextual_search_value() -> None:
    target = TargetConfig(app_id="YouTube", platform=Platform.ANDROID)
    policy = InputPolicy(target)
    element = make_element(
        element_id="#search",
        role="input",
        text="Search",
        metadata={"input_type": "search"},
    )

    generated = policy.generate(element)

    assert generated is not None
    assert generated.category is InputSemanticCategory.SEARCH_QUERY
    assert generated.value == "city walking tour"


def test_input_policy_requires_reference_for_sensitive_credentials() -> None:
    target = TargetConfig(app_id="Banking", platform=Platform.WEB)
    policy = InputPolicy(target)
    element = make_element(
        element_id="#password",
        role="input",
        metadata={"type": "password", "placeholder": "Password"},
    )

    generated = policy.generate(element)

    assert generated is not None
    assert generated.category is InputSemanticCategory.PASSWORD
    assert generated.value is None
    assert generated.requires_reference is True


def test_input_policy_honors_explicit_target_overrides() -> None:
    target = TargetConfig(
        app_id="Maps",
        platform=Platform.ANDROID,
        exploration_inputs={"location": "Bengaluru"},
    )
    policy = InputPolicy(target)
    element = make_element(
        element_id="#where-to",
        role="input",
        text="Where to?",
        metadata={"hint": "Enter location"},
    )

    generated = policy.generate(element)

    assert generated is not None
    assert generated.category is InputSemanticCategory.DESTINATION
    assert generated.value == "Bengaluru"
    assert generated.source == "target.override"


def test_input_policy_can_be_restricted_to_provided_inputs_only() -> None:
    target = TargetConfig(app_id="Travel", platform=Platform.WEB, input_mode=InputMode.PROVIDED_ONLY)
    policy = InputPolicy(target)
    element = make_element(
        element_id="#origin",
        role="input",
        text="Origin",
        metadata={"placeholder": "From"},
    )

    assert policy.generate(element) is None

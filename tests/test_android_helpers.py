"""Android-specific exploration and recovery helper tests."""

from flowscope.adapters.android import AndroidExplorationHelper
from flowscope.schemas.core import PerceivedState, Platform


def make_state(
    raw_state_id: str,
    *,
    visible_text: list[str] | None = None,
    nav_regions: list[str] | None = None,
    dialogs: list[str] | None = None,
) -> PerceivedState:
    return PerceivedState(
        raw_state_id=raw_state_id,
        platform=Platform.ANDROID,
        visible_text=visible_text or [],
        elements=[],
        forms_detected=[],
        nav_regions=nav_regions or [],
        dialogs_detected=dialogs or [],
        outcome_signals=[],
    )


def test_scroll_to_reveal_action_uses_mobile_discovery_swipe() -> None:
    helper = AndroidExplorationHelper()

    action = helper.scroll_to_reveal_action(state_id="state-1")

    assert action.action_type.value == "swipe"
    assert action.metadata["mode"] == "discovery-scroll"


def test_recovery_prefers_overlay_and_keyboard_dismissal() -> None:
    helper = AndroidExplorationHelper()
    permission_state = make_state("state-perm", dialogs=["Allow permission while using the app"])
    keyboard_state = make_state("state-key", visible_text=["keyboard visible"])

    permission_plan = helper.choose_recovery_plan(permission_state)
    keyboard_plan = helper.choose_recovery_plan(keyboard_state)

    assert permission_plan.strategy == "dismiss_overlay"
    assert permission_plan.action is not None and permission_plan.action.action_type.value == "back"
    assert keyboard_plan.strategy == "hide_keyboard"


def test_recovery_records_webview_context_hooks() -> None:
    helper = AndroidExplorationHelper()
    webview_state = make_state("state-webview", nav_regions=["webview"])

    plan = helper.choose_recovery_plan(webview_state)
    helper.record_webview_context(state_id="state-webview", trigger=plan.strategy)

    records = helper.webview_records()

    assert plan.strategy == "back_stack_recovery"
    assert len(records) == 1
    assert records[0].context_hint == "webview"

"""Android-specific exploration and recovery helpers."""

from __future__ import annotations

from dataclasses import dataclass

from flowscope.schemas.core import ActionType, ConcreteAction, PerceivedState


@dataclass(frozen=True)
class RecoveryPlan:
    """Deterministic Android recovery plan."""

    strategy: str
    action: ConcreteAction | None = None
    reason: str = ""


@dataclass(frozen=True)
class WebViewContextRecord:
    """Recorded webview context-switch hook."""

    state_id: str
    context_hint: str
    trigger: str


class AndroidExplorationHelper:
    """Android-specific helpers for discovery and recovery."""

    def __init__(self) -> None:
        self._webview_records: list[WebViewContextRecord] = []

    def scroll_to_reveal_action(self, *, state_id: str) -> ConcreteAction:
        """Create a deterministic swipe action used for discovery scrolling."""

        return ConcreteAction(
            action_id=f"{state_id}:scroll-reveal",
            action_type=ActionType.SWIPE,
            metadata={
                "start_x": "500",
                "start_y": "1500",
                "end_x": "500",
                "end_y": "500",
                "duration_ms": "350",
                "mode": "discovery-scroll",
            },
        )

    def choose_recovery_plan(self, perceived_state: PerceivedState) -> RecoveryPlan:
        """Choose a deterministic recovery plan from Android-specific signals."""

        dialog_text = " ".join(perceived_state.dialogs_detected).lower()
        visible_text = " ".join(perceived_state.visible_text).lower()
        nav_text = " ".join(perceived_state.nav_regions).lower()

        if "permission" in dialog_text or "permission" in visible_text:
            return RecoveryPlan(
                strategy="dismiss_overlay",
                action=ConcreteAction(
                    action_id=f"{perceived_state.raw_state_id}:dismiss-overlay",
                    action_type=ActionType.BACK,
                ),
                reason="Permission prompt detected",
            )
        if "keyboard" in visible_text:
            return RecoveryPlan(
                strategy="hide_keyboard",
                action=ConcreteAction(
                    action_id=f"{perceived_state.raw_state_id}:hide-keyboard",
                    action_type=ActionType.BACK,
                ),
                reason="Soft keyboard detected",
            )
        if "webview" in nav_text:
            return RecoveryPlan(
                strategy="back_stack_recovery",
                action=ConcreteAction(
                    action_id=f"{perceived_state.raw_state_id}:back-stack",
                    action_type=ActionType.BACK,
                ),
                reason="WebView context detected",
            )
        return RecoveryPlan(
            strategy="back_stack_recovery",
            action=ConcreteAction(
                action_id=f"{perceived_state.raw_state_id}:back-stack-default",
                action_type=ActionType.BACK,
            ),
            reason="Default mobile back stack recovery",
        )

    def record_webview_context(self, *, state_id: str, trigger: str) -> None:
        """Record a webview context-switch hook for later use."""

        self._webview_records.append(
            WebViewContextRecord(state_id=state_id, context_hint="webview", trigger=trigger)
        )

    def webview_records(self) -> list[WebViewContextRecord]:
        """Return recorded webview context hooks."""

        return list(self._webview_records)

"""Deterministic exploration objective generation."""

from __future__ import annotations

from flowscope.appmodel import AppModelInferenceService
from flowscope.exploration.objectives import ExplorationObjective
from flowscope.exploration.input_policy import InputPolicy
from flowscope.schemas.core import (
    ActionType,
    AuthConfig,
    AuthMode,
    CanonicalState,
    Element,
    ScreenArchetype,
    TargetConfig,
    TransitionSemantic,
)


class DeterministicExplorer:
    """Generate deterministic click-first objectives from visible elements."""

    def __init__(
        self,
        *,
        auth: AuthConfig | None = None,
        exploration_inputs: dict[str, str] | None = None,
        target: TargetConfig | None = None,
    ) -> None:
        self.auth = auth
        self.exploration_inputs = exploration_inputs or {}
        self.target = target
        self.input_policy = InputPolicy(target) if target is not None else None
        self.app_model = AppModelInferenceService()
        self._seen_targets: set[str] = set()
        self._resolved_sections: set[str] = set()

    def derive_objectives(
        self,
        state: CanonicalState,
        elements: list[Element],
        *,
        depth: int,
    ) -> list[ExplorationObjective]:
        """Create exploration objectives for interactable elements in a state."""

        objectives: list[ExplorationObjective] = []
        screen = self.app_model.infer_screen(state)
        if screen.section_id:
            self._resolved_sections.add(screen.section_id)
        for element in elements:
            target = element.css_selector or element.element_id
            if not element.interactable or target is None:
                continue
            for action_type, value in self._actions_for_element(target=target, element=element):
                novelty = self._score_objective(target=target, element=element, action_type=action_type)
                model_score, objective_type = self._model_priority(
                    state=state,
                    screen_archetype=screen.archetype,
                    target=target,
                    element=element,
                    action_type=action_type,
                )
                objective_id = f"{state.fingerprint}:{action_type.value}:{target}:{depth}"
                label = element.text or target
                rationale = f"Interact with {element.role or 'element'} {label}"
                objectives.append(
                    ExplorationObjective(
                        objective_id=objective_id,
                        state_id=state.state_id,
                        target_element_id=target,
                        action_type=action_type,
                        depth=depth,
                        novelty_score=novelty,
                        model_score=model_score,
                        objective_type=objective_type,
                        rationale=rationale,
                        value=value,
                    )
                )
        return sorted(objectives, key=lambda item: (-item.model_score, -item.novelty_score, item.target_element_id or ""))

    def mark_executed(self, objective: ExplorationObjective) -> None:
        """Record an executed target so revisits are down-ranked."""

        if objective.target_element_id is not None:
            self._seen_targets.add(objective.target_element_id)

    def _score_objective(self, *, target: str, element: Element, action_type: ActionType) -> float:
        novelty = 1.0 if target not in self._seen_targets else 0.2
        if self.auth is None:
            return min(1.0, novelty + (0.1 if action_type is ActionType.TYPE else 0.0))

        haystack = " ".join(part for part in (target, element.text or "", element.role or "") if part).lower()
        guest_match = any(keyword.lower() in haystack for keyword in self.auth.guest_keywords)
        login_match = any(keyword.lower() in haystack for keyword in self.auth.login_keywords)
        create_account_match = any(keyword.lower() in haystack for keyword in self.auth.create_account_keywords)

        if self.auth.prefer_guest_path and guest_match:
            novelty = min(1.0, novelty + 0.5)
        if create_account_match:
            novelty = min(novelty, 0.05 if self.auth.mode is AuthMode.AVOID else 0.15)
        elif login_match:
            if self.auth.mode is AuthMode.AVOID:
                novelty = min(novelty, 0.05)
            elif self.auth.mode is AuthMode.OPTIONAL and self.auth.prefer_guest_path:
                novelty = min(novelty, 0.35)
        if action_type is ActionType.TYPE:
            novelty = min(1.0, novelty + 0.1)
        return novelty

    def _actions_for_element(self, *, target: str, element: Element) -> list[tuple[ActionType, str | None]]:
        action_hint = element.metadata.get("action_type", "").lower()
        if action_hint == ActionType.BACK.value:
            return [(ActionType.BACK, None)]
        if self._is_text_input(element):
            if self.input_policy is None:
                return [(ActionType.TYPE, self._input_value_for(target=target, element=element))]
            generated = self.input_policy.generate(element)
            if generated is None or generated.value is None:
                return []
            return [(ActionType.TYPE, generated.value)]
        return [(ActionType.CLICK, None)]

    def _model_priority(
        self,
        *,
        state: CanonicalState,
        screen_archetype: ScreenArchetype,
        target: str,
        element: Element,
        action_type: ActionType,
    ) -> tuple[float, str]:
        label = " ".join(
            part for part in (element.text or "", element.role or "", target, element.metadata.get("hint", "")) if part
        ).strip()
        semantic, confidence = self.app_model.infer_transition_semantic(
            label=label or target,
            from_screen=self.app_model.infer_screen(state),
        )
        score = confidence
        objective_type = semantic.value

        if screen_archetype in {ScreenArchetype.PERMISSION_PROMPT, ScreenArchetype.DIALOG}:
            if semantic in {TransitionSemantic.DISMISS_DIALOG, TransitionSemantic.CONTINUE_GUEST, TransitionSemantic.GRANT_PERMISSION}:
                score = min(1.0, score + 0.2)
            elif semantic is TransitionSemantic.AUTHENTICATE:
                score = min(score, 0.2)
        elif screen_archetype in {ScreenArchetype.SIGN_IN, ScreenArchetype.SIGN_UP}:
            if semantic is TransitionSemantic.CONTINUE_GUEST:
                score = min(1.0, score + 0.25)
            elif semantic is TransitionSemantic.AUTHENTICATE and self.auth and self.auth.mode is AuthMode.AVOID:
                score = 0.05
        elif screen_archetype is ScreenArchetype.SEARCH:
            if action_type is ActionType.TYPE:
                score = max(score, 0.93)
                objective_type = "seed_search_input"
            elif semantic is TransitionSemantic.SUBMIT_SEARCH:
                score = max(score, 0.84)
        elif screen_archetype in {ScreenArchetype.SEARCH_RESULTS, ScreenArchetype.LISTING}:
            if semantic in {TransitionSemantic.SELECT_RESULT, TransitionSemantic.OPEN_DETAIL}:
                score = max(score, 0.87)
                objective_type = "probe_result_branch"
        elif screen_archetype in {ScreenArchetype.HOME, ScreenArchetype.ONBOARDING}:
            if semantic in {TransitionSemantic.PRIMARY_NAVIGATION, TransitionSemantic.CONTINUE_GUEST}:
                score = max(score, 0.8)

        if action_type is ActionType.BACK:
            score = max(score, 0.65 if screen_archetype in {ScreenArchetype.PERMISSION_PROMPT, ScreenArchetype.DIALOG} else 0.3)
            objective_type = "recover_navigation"
        if action_type is ActionType.TYPE and screen_archetype not in {ScreenArchetype.SEARCH, ScreenArchetype.SIGN_IN, ScreenArchetype.SIGN_UP}:
            score = max(score, 0.6)
        return min(1.0, score), objective_type

    def _is_text_input(self, element: Element) -> bool:
        role = (element.role or "").lower()
        text = (element.text or "").lower()
        input_type = element.metadata.get("input_type", "").lower()
        return any(token in role for token in ("input", "edittext", "textbox", "textarea", "search")) or (
            "search" in text and "button" not in role
        ) or input_type in {"text", "search", "url", "email", "tel", "number", "date", "password"}

    def _input_value_for(self, *, target: str, element: Element) -> str:
        haystack = " ".join(part for part in (target, element.text or "", element.role or "") if part).lower()
        for key, value in self.exploration_inputs.items():
            if key.lower() in haystack:
                return value
        if any(token in haystack for token in ("url", "address", "omnibox", "search")):
            return "https://example.com"
        return "FlowScope"

"""Inference service for explicit app structure models."""

from __future__ import annotations

from collections import defaultdict

from flowscope.schemas.core import (
    AppModel,
    CanonicalState,
    GateModel,
    GateType,
    ScreenArchetype,
    ScreenModel,
    SectionModel,
    TargetConfig,
    Transition,
    TransitionModel,
    TransitionSemantic,
)


class AppModelInferenceService:
    """Build an explicit app model from explored states and transitions."""

    def infer_screen(self, state: CanonicalState) -> ScreenModel:
        """Infer a screen model for a single canonical state."""

        return self._infer_screen(state)

    def infer_transition_semantic(
        self,
        *,
        label: str,
        from_screen: ScreenModel | None,
        to_screen: ScreenModel | None = None,
    ) -> tuple[TransitionSemantic, float]:
        """Infer semantic meaning for a possible or observed transition."""

        lowered = label.lower()
        semantic = TransitionSemantic.UNKNOWN
        confidence = 0.5

        if "back" in lowered:
            semantic = TransitionSemantic.BACK_NAVIGATION
            confidence = 0.95
        elif "allow" in lowered and to_screen and to_screen.archetype is not ScreenArchetype.PERMISSION_PROMPT:
            semantic = TransitionSemantic.GRANT_PERMISSION
            confidence = 0.86
        elif any(token in lowered for token in ("deny", "don't allow", "not now")):
            semantic = TransitionSemantic.DENY_PERMISSION
            confidence = 0.82
        elif any(token in lowered for token in ("guest", "skip", "continue without", "use without")):
            semantic = TransitionSemantic.CONTINUE_GUEST
            confidence = 0.9
        elif any(token in lowered for token in ("search", "submit")):
            semantic = TransitionSemantic.SUBMIT_SEARCH
            confidence = 0.84
        elif any(token in lowered for token in ("open result", "select result", "open article")):
            semantic = TransitionSemantic.SELECT_RESULT
            confidence = 0.84
        elif any(token in lowered for token in ("detail", "open", "view")) and to_screen and to_screen.archetype is ScreenArchetype.DETAIL:
            semantic = TransitionSemantic.OPEN_DETAIL
            confidence = 0.8
        elif any(token in lowered for token in ("settings", "preferences")):
            semantic = TransitionSemantic.OPEN_SETTINGS
            confidence = 0.88
        elif any(token in lowered for token in ("sign in", "log in", "continue")) and to_screen and to_screen.archetype in {
            ScreenArchetype.SIGN_IN,
            ScreenArchetype.ACCOUNT,
        }:
            semantic = TransitionSemantic.AUTHENTICATE
            confidence = 0.82
        elif to_screen and to_screen.archetype is ScreenArchetype.SUCCESS:
            semantic = TransitionSemantic.COMPLETE_TASK
            confidence = 0.82
        elif from_screen and to_screen and from_screen.section_id != to_screen.section_id:
            semantic = TransitionSemantic.PRIMARY_NAVIGATION
            confidence = 0.7
        elif from_screen and from_screen.archetype is ScreenArchetype.DIALOG:
            semantic = TransitionSemantic.DISMISS_DIALOG
            confidence = 0.68
        return semantic, confidence

    def infer(
        self,
        *,
        run_id: str,
        target: TargetConfig,
        states: list[CanonicalState],
        transitions: list[Transition],
    ) -> AppModel:
        screens = [self._infer_screen(state) for state in sorted(states, key=lambda item: item.state_id)]
        screens_by_id = {screen.state_id: screen for screen in screens}
        sections = self._build_sections(screens)
        screens = [screen.model_copy(update={"section_id": self._section_for(screen.archetype)}) for screen in screens]
        transition_models = [
            self._infer_transition(transition, screens_by_id=screens_by_id)
            for transition in sorted(transitions, key=lambda item: item.transition_id)
        ]
        gates = self._build_gates(screens)

        return AppModel(
            model_id=f"{run_id}:app-model",
            run_id=run_id,
            entry_state_id=min((state.state_id for state in states), default=None),
            screens=screens,
            transitions=transition_models,
            sections=sections,
            gates=gates,
        )

    def build_sections(self, screens: list[ScreenModel]) -> list[SectionModel]:
        """Build section groupings from inferred screens."""

        return self._build_sections(screens)

    def build_gates(self, screens: list[ScreenModel]) -> list[GateModel]:
        """Build inferred gates from inferred screens."""

        return self._build_gates(screens)

    def _infer_screen(self, state: CanonicalState) -> ScreenModel:
        label = state.semantic_summary.strip() or self._humanize(state.state_id)
        lowered = label.lower()
        archetype = ScreenArchetype.UNKNOWN
        confidence = 0.55
        inferred_from = [state.semantic_summary] if state.semantic_summary else []

        if any(token in lowered for token in ("permission prompt", "allow notifications", "allow access")):
            archetype = ScreenArchetype.PERMISSION_PROMPT
            confidence = 0.95
        elif any(token in lowered for token in ("sign-in prompt", "sign-in screen", "login", "log in")):
            archetype = ScreenArchetype.SIGN_IN
            confidence = 0.93
        elif any(token in lowered for token in ("sign-up screen", "create account", "register")):
            archetype = ScreenArchetype.SIGN_UP
            confidence = 0.9
        elif any(token in lowered for token in ("onboarding", "welcome", "first run", "get started")):
            archetype = ScreenArchetype.ONBOARDING
            confidence = 0.88
        elif any(token in lowered for token in ("search results",)):
            archetype = ScreenArchetype.SEARCH_RESULTS
            confidence = 0.94
        elif any(token in lowered for token in ("search form", "search screen", "search")):
            archetype = ScreenArchetype.SEARCH
            confidence = 0.82
        elif any(token in lowered for token in ("detail view", "details", "overview")):
            archetype = ScreenArchetype.DETAIL
            confidence = 0.83
        elif any(token in lowered for token in ("settings", "preferences", "privacy", "security")):
            archetype = ScreenArchetype.SETTINGS
            confidence = 0.92
        elif any(token in lowered for token in ("account", "profile", "manage account")):
            archetype = ScreenArchetype.ACCOUNT
            confidence = 0.88
        elif any(token in lowered for token in ("confirmation", "success", "completed")):
            archetype = ScreenArchetype.SUCCESS
            confidence = 0.9
        elif any(token in lowered for token in ("error", "failed", "try again")):
            archetype = ScreenArchetype.ERROR
            confidence = 0.86
        elif any(token in lowered for token in ("dialog", "prompt", "sheet")):
            archetype = ScreenArchetype.DIALOG
            confidence = 0.75
        elif any(token in lowered for token in ("web view", "webview")):
            archetype = ScreenArchetype.WEBVIEW
            confidence = 0.8
        elif any(token in lowered for token in ("home", "start", "feed")):
            archetype = ScreenArchetype.HOME
            confidence = 0.8
        elif any(token in lowered for token in ("results", "listing", "browse")):
            archetype = ScreenArchetype.LISTING
            confidence = 0.72

        return ScreenModel(
            state_id=state.state_id,
            label=label,
            archetype=archetype,
            section_id=self._section_for(archetype),
            confidence=confidence,
            inferred_from=inferred_from,
        )

    def _infer_transition(
        self,
        transition: Transition,
        *,
        screens_by_id: dict[str, ScreenModel],
    ) -> TransitionModel:
        label = (transition.action_summary or self._humanize(transition.action_id)).strip()
        from_screen = screens_by_id.get(transition.from_state_id)
        to_screen = screens_by_id.get(transition.to_state_id)
        semantic, confidence = self.infer_transition_semantic(label=label, from_screen=from_screen, to_screen=to_screen)

        return TransitionModel(
            transition_id=transition.transition_id,
            from_state_id=transition.from_state_id,
            to_state_id=transition.to_state_id,
            label=label,
            semantic=semantic,
            confidence=confidence,
        )

    def _build_sections(self, screens: list[ScreenModel]) -> list[SectionModel]:
        grouped: dict[str, list[ScreenModel]] = defaultdict(list)
        for screen in screens:
            grouped[screen.section_id or "general"].append(screen)

        sections: list[SectionModel] = []
        for section_id in sorted(grouped):
            screens_in_section = grouped[section_id]
            sections.append(
                SectionModel(
                    section_id=section_id,
                    label=self._humanize(section_id),
                    state_ids=[screen.state_id for screen in screens_in_section],
                    archetypes=list(dict.fromkeys(screen.archetype for screen in screens_in_section)),
                )
            )
        return sections

    def _build_gates(self, screens: list[ScreenModel]) -> list[GateModel]:
        gates: list[GateModel] = []
        for screen in screens:
            gate_type: GateType | None = None
            if screen.archetype is ScreenArchetype.PERMISSION_PROMPT:
                gate_type = GateType.PERMISSION
            elif screen.archetype in {ScreenArchetype.SIGN_IN, ScreenArchetype.SIGN_UP}:
                gate_type = GateType.AUTH
            elif screen.archetype is ScreenArchetype.ONBOARDING:
                gate_type = GateType.ONBOARDING
            if gate_type is None:
                continue
            gates.append(
                GateModel(
                    gate_id=f"{screen.state_id}:gate",
                    state_id=screen.state_id,
                    gate_type=gate_type,
                    label=screen.label,
                    blocking=True,
                    confidence=screen.confidence,
                )
            )
        return gates

    def _section_for(self, archetype: ScreenArchetype) -> str:
        if archetype in {ScreenArchetype.HOME, ScreenArchetype.ONBOARDING}:
            return "entry"
        if archetype in {ScreenArchetype.SIGN_IN, ScreenArchetype.SIGN_UP, ScreenArchetype.ACCOUNT}:
            return "account"
        if archetype is ScreenArchetype.PERMISSION_PROMPT:
            return "permissions"
        if archetype in {ScreenArchetype.SEARCH, ScreenArchetype.SEARCH_RESULTS, ScreenArchetype.LISTING}:
            return "discovery"
        if archetype is ScreenArchetype.DETAIL:
            return "detail"
        if archetype is ScreenArchetype.SETTINGS:
            return "settings"
        if archetype is ScreenArchetype.SUCCESS:
            return "completion"
        if archetype is ScreenArchetype.ERROR:
            return "recovery"
        if archetype in {ScreenArchetype.DIALOG, ScreenArchetype.WEBVIEW}:
            return "overlay"
        return "general"

    def _humanize(self, value: str) -> str:
        leaf = value.split(":")[-1]
        compact = leaf.replace("_", " ").replace("-", " ").strip()
        return compact[:1].upper() + compact[1:] if compact else value

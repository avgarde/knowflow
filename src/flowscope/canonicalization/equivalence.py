"""Deterministic state canonicalization and equivalence scoring."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from flowscope.schemas.core import CanonicalState, Element, PerceivedState


class CanonicalizationConfig(BaseModel):
    """Configuration knobs for conservative state equivalence."""

    model_config = ConfigDict(extra="forbid", strict=True)

    equivalence_threshold: float = Field(default=0.9, ge=0.0, le=1.0)
    allow_scroll_variant_merge: bool = False
    visible_text_limit: int = Field(default=8, ge=1)
    element_signature_limit: int = Field(default=12, ge=1)


@dataclass(frozen=True)
class SignatureParts:
    """Normalized components used to derive fingerprints and scores."""

    semantic_summary: str
    structural_signature: str
    feature_tokens: tuple[str, ...]


class Canonicalizer:
    """Builds canonical states and conservative equivalence scores."""

    def __init__(self, config: CanonicalizationConfig | None = None) -> None:
        self.config = config or CanonicalizationConfig()

    def canonicalize(self, perceived_state: PerceivedState, *, state_id: str) -> CanonicalState:
        """Create a canonical state from a perceived state."""

        signature = self._build_signature(perceived_state)
        fingerprint_source = f"{perceived_state.platform}|{signature.structural_signature}|{signature.semantic_summary}"
        fingerprint = hashlib.sha256(fingerprint_source.encode("utf-8")).hexdigest()
        return CanonicalState(
            state_id=state_id,
            fingerprint=fingerprint,
            semantic_summary=signature.semantic_summary,
            structural_signature=signature.structural_signature,
        )

    def equivalence_score(self, left: PerceivedState, right: PerceivedState) -> float:
        """Compute a conservative equivalence score between two perceived states."""

        left_signature = self._build_signature(left)
        right_signature = self._build_signature(right)

        structure_score = 1.0 if left_signature.structural_signature == right_signature.structural_signature else 0.0
        semantic_score = self._jaccard(
            set(left_signature.semantic_summary.split(" | ")),
            set(right_signature.semantic_summary.split(" | ")),
        )
        feature_score = self._jaccard(set(left_signature.feature_tokens), set(right_signature.feature_tokens))

        return round((0.55 * structure_score) + (0.3 * semantic_score) + (0.15 * feature_score), 4)

    def are_equivalent(self, left: PerceivedState, right: PerceivedState) -> bool:
        """Return whether two perceived states should be treated as equivalent."""

        if left.platform != right.platform:
            return False
        return self.equivalence_score(left, right) >= self.config.equivalence_threshold

    def _build_signature(self, perceived_state: PerceivedState) -> SignatureParts:
        visible_text = tuple(
            self._normalize_text(text)
            for text in perceived_state.visible_text[: self.config.visible_text_limit]
            if self._normalize_text(text)
        )
        forms = tuple(self._normalize_text(name) for name in perceived_state.forms_detected if self._normalize_text(name))
        navs = tuple(self._normalize_text(name) for name in perceived_state.nav_regions if self._normalize_text(name))
        dialogs = tuple(
            self._normalize_text(name) for name in perceived_state.dialogs_detected if self._normalize_text(name)
        )
        outcomes = tuple(
            self._normalize_text(signal) for signal in perceived_state.outcome_signals if self._normalize_text(signal)
        )

        element_tokens = tuple(
            self._element_signature(element)
            for element in perceived_state.elements[: self.config.element_signature_limit]
            if self._element_signature(element)
        )
        semantic_summary = self._summarize_state(
            perceived_state=perceived_state,
            visible_text=visible_text,
            forms=forms,
            navs=navs,
            dialogs=dialogs,
            outcomes=outcomes,
        )
        structural_signature = " || ".join(
            [
                f"text:{','.join(visible_text)}",
                f"forms:{','.join(forms)}",
                f"nav:{','.join(navs)}",
                f"dialogs:{','.join(dialogs)}",
                f"outcomes:{','.join(outcomes)}",
                f"elements:{','.join(sorted(element_tokens))}",
                self._viewport_marker(perceived_state),
            ]
        )
        feature_tokens = tuple(sorted({*forms, *navs, *dialogs, *outcomes, *element_tokens}))
        return SignatureParts(
            semantic_summary=semantic_summary or perceived_state.platform.value,
            structural_signature=structural_signature,
            feature_tokens=feature_tokens,
        )

    def _summarize_state(
        self,
        *,
        perceived_state: PerceivedState,
        visible_text: tuple[str, ...],
        forms: tuple[str, ...],
        navs: tuple[str, ...],
        dialogs: tuple[str, ...],
        outcomes: tuple[str, ...],
    ) -> str:
        all_text = tuple(dict.fromkeys((*visible_text, *forms, *navs, *dialogs, *outcomes, *self._element_texts(perceived_state))))

        has_text_inputs = any(
            any(token in (element.role or "").lower() for token in ("input", "edittext", "textbox", "search"))
            or element.metadata.get("input_type", "").lower() in {"text", "search", "url", "email", "tel", "number", "date", "password"}
            for element in perceived_state.elements
        )

        if self._contains_any(all_text, {"permission", "allow", "notifications", "location", "contacts", "camera"}):
            return "Permission Prompt"
        if dialogs and self._contains_any(all_text, {"sign in", "signin", "log in", "login", "continue as", "use without"}):
            return "Sign-In Prompt"
        if self._contains_any(all_text, {"sign in", "signin", "log in", "login"}) and forms:
            return "Sign-In Screen"
        if self._contains_any(all_text, {"create account", "sign up", "signup", "register"}):
            return "Sign-Up Screen"
        if has_text_inputs and self._contains_any(all_text, {"search", "find", "query"}):
            anchor = self._best_anchor(tuple(value for value in visible_text if "settings" not in value and "account" not in value))
            return f"{anchor} Form" if anchor else "Search Form"
        if self._contains_any(all_text, {"success", "confirmed", "confirmation", "completed", "done"}):
            anchor = self._best_anchor(outcomes or visible_text)
            if anchor:
                return f"{anchor} Confirmation"
            return "Success Confirmation"
        if self._looks_like_search_results(all_text):
            anchor = self._best_anchor(visible_text)
            if anchor and anchor.lower() not in {"search results", "results"}:
                return f"{anchor} Search Results"
            return "Search Results"
        if self._contains_any(all_text, {"settings", "preferences", "privacy", "security"}):
            return "Settings Screen"
        if self._contains_any(all_text, {"account", "profile", "your channel", "manage account"}):
            return "Account Screen"
        if self._contains_any(all_text, {"details", "detail", "overview", "description"}) or self._looks_like_detail_view(
            perceived_state
        ):
            anchor = self._best_anchor(visible_text)
            if anchor:
                return f"{anchor} Detail View"
            return "Detail View"
        if forms:
            anchor = self._best_anchor(forms)
            return f"{anchor} Form" if anchor else "Form Screen"
        if dialogs:
            anchor = self._best_anchor(dialogs)
            return f"{anchor} Dialog" if anchor else "Dialog"
        if navs and self._contains_any(navs, {"webview"}):
            anchor = self._best_anchor(visible_text)
            return f"{anchor} Web View" if anchor else "Web View"

        anchor = self._best_anchor(visible_text)
        if anchor:
            return f"{anchor} Screen"
        return perceived_state.platform.value.title()

    def _element_signature(self, element: Element) -> str:
        role = self._normalize_text(element.role or "unknown")
        text = self._normalize_text(element.text or "")
        flags = f"visible={int(element.visible)};enabled={int(element.enabled)};interactable={int(element.interactable)}"
        return "|".join(part for part in (role, text, flags) if part)

    def _element_texts(self, perceived_state: PerceivedState) -> tuple[str, ...]:
        values: list[str] = []
        for element in perceived_state.elements:
            for candidate in (
                element.text,
                element.role,
                element.metadata.get("placeholder"),
                element.metadata.get("aria_label"),
                element.metadata.get("hint"),
                element.metadata.get("content_desc"),
            ):
                normalized = self._normalize_text(candidate or "")
                if normalized:
                    values.append(normalized)
        return tuple(values)

    def _looks_like_search_results(self, tokens: tuple[str, ...]) -> bool:
        if self._contains_any(tokens, {"search results", "results for", "showing results", "top results"}):
            return True
        if "search" in " ".join(tokens) and self._contains_any(tokens, {"result", "results"}):
            return True
        return False

    def _looks_like_detail_view(self, perceived_state: PerceivedState) -> bool:
        headings = [self._normalize_text(text) for text in perceived_state.visible_text[:3] if self._normalize_text(text)]
        interactables = [element for element in perceived_state.elements if element.interactable]
        return bool(headings) and len(interactables) <= 2

    def _contains_any(self, haystack: tuple[str, ...], needles: set[str]) -> bool:
        combined = " ".join(haystack)
        return any(needle in combined for needle in needles)

    def _best_anchor(self, values: tuple[str, ...]) -> str | None:
        for value in values:
            cleaned = self._humanize_phrase(value)
            if cleaned and cleaned.lower() not in {"ok", "next", "continue", "allow", "skip", "back"}:
                return cleaned
        return None

    def _humanize_phrase(self, value: str) -> str:
        compact = " ".join(value.split())
        if not compact:
            return ""
        words = compact.split()
        trimmed = " ".join(words[:4])
        return trimmed.title()

    def _viewport_marker(self, perceived_state: PerceivedState) -> str:
        if self.config.allow_scroll_variant_merge:
            return "viewport:any"
        if perceived_state.outcome_signals:
            return "viewport:anchored-outcome"
        return f"viewport:text-count-{len(perceived_state.visible_text)}"

    def _normalize_text(self, value: str) -> str:
        return " ".join(value.lower().split())

    def _jaccard(self, left: set[str], right: set[str]) -> float:
        if not left and not right:
            return 1.0
        if not left or not right:
            return 0.0
        return len(left & right) / len(left | right)

"""Deterministic HTML extraction helpers for web perception."""

from __future__ import annotations

from html.parser import HTMLParser

from flowscope.schemas.core import Element, Platform

BLOCK_TAGS = {
    "article",
    "button",
    "div",
    "footer",
    "form",
    "h1",
    "h2",
    "h3",
    "header",
    "label",
    "li",
    "main",
    "nav",
    "option",
    "p",
    "section",
    "span",
    "summary",
    "textarea",
}
INTERACTABLE_TAGS = {"a", "button", "input", "option", "select", "summary", "textarea"}
FORM_CONTROL_TAGS = {"input", "select", "textarea"}
OUTCOME_KEYWORDS = {"success", "saved", "completed", "confirmed", "error", "failed", "retry"}
OUTCOME_TAGS = {"dialog", "p", "span"}


def normalize_role(tag: str, attrs: dict[str, str]) -> str | None:
    """Map raw HTML tags and ARIA roles to normalized roles."""

    if "role" in attrs:
        return attrs["role"].strip() or None
    if tag == "a":
        return "link"
    if tag == "button":
        return "button"
    if tag in {"input", "select", "textarea"}:
        return "input"
    if tag == "form":
        return "form"
    if tag == "dialog":
        return "dialog"
    if tag == "nav":
        return "navigation"
    return tag if tag in {"main", "section", "article"} else None


def is_hidden(attrs: dict[str, str]) -> bool:
    """Infer whether an element is hidden from simple HTML attributes."""

    style = attrs.get("style", "").replace(" ", "").lower()
    aria_hidden = attrs.get("aria-hidden", "").lower() == "true"
    return "display:none" in style or "visibility:hidden" in style or "hidden" in attrs or aria_hidden


def is_enabled(attrs: dict[str, str]) -> bool:
    """Infer whether an element is enabled from HTML attributes."""

    disabled = "disabled" in attrs
    aria_disabled = attrs.get("aria-disabled", "").lower() == "true"
    return not disabled and not aria_disabled


def compact_text(text: str) -> str:
    """Normalize whitespace for extracted text."""

    return " ".join(text.split())


class HtmlSignalParser(HTMLParser):
    """Parses HTML into deterministic element and signal summaries."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[Element] = []
        self.visible_text: list[str] = []
        self.forms_detected: list[str] = []
        self.nav_regions: list[str] = []
        self.dialogs_detected: list[str] = []
        self.outcome_signals: list[str] = []
        self._stack: list[dict[str, object]] = []
        self._text_buffer: list[str] = []
        self._element_counter = 0

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        attrs = {key: value or "" for key, value in attrs_list}
        visible = not is_hidden(attrs)
        enabled = is_enabled(attrs)
        role = normalize_role(tag, attrs)
        element_id = self._derive_element_id(tag, attrs)
        interactable = tag in INTERACTABLE_TAGS or role in {"button", "link", "textbox", "tab"}

        self._stack.append(
            {
                "tag": tag,
                "attrs": attrs,
                "visible": visible,
                "enabled": enabled,
                "role": role,
                "element_id": element_id,
                "start_text_index": len(self._text_buffer),
                "child_text_count": 0,
            }
        )

        if visible and tag == "form":
            self.forms_detected.append(self._label_for(tag, attrs, fallback="form"))
        if visible and (tag == "nav" or role == "navigation"):
            self.nav_regions.append(self._label_for(tag, attrs, fallback="navigation"))
        if visible and (tag == "dialog" or role == "dialog"):
            self.dialogs_detected.append(self._label_for(tag, attrs, fallback="dialog"))

    def handle_endtag(self, tag: str) -> None:
        if not self._stack:
            return

        node = self._stack.pop()
        if node["tag"] != tag:
            return

        start = int(node["start_text_index"])
        text = compact_text(" ".join(self._text_buffer[start:]))
        parent = self._stack[-1] if self._stack else None
        if text and bool(node["visible"]) and self._should_capture_text(tag):
            if text not in self.visible_text:
                self.visible_text.append(text)
            if (
                self._should_capture_outcome(tag, str(node["role"]), text, int(node["child_text_count"]))
                and text not in self.outcome_signals
            ):
                self.outcome_signals.append(text)
        if parent is not None and text:
            parent["child_text_count"] = int(parent["child_text_count"]) + 1

        role = node["role"]
        if role is not None or tag in INTERACTABLE_TAGS:
            self.elements.append(
                Element(
                    element_id=str(node["element_id"]),
                    platform=Platform.WEB,
                    role=role,
                    text=text or None,
                    interactable=self._is_interactable(tag, role, bool(node["enabled"]), bool(node["visible"])),
                    visible=bool(node["visible"]),
                    enabled=bool(node["enabled"]),
                    css_selector=self._selector_for(node["attrs"]),
                    metadata=self._metadata_for(tag, node["attrs"]),
                )
            )

    def handle_data(self, data: str) -> None:
        text = compact_text(data)
        if text:
            self._text_buffer.append(text)

    def _derive_element_id(self, tag: str, attrs: dict[str, str]) -> str:
        if attrs.get("id"):
            return f"#{attrs['id']}"
        if attrs.get("name"):
            return f"{tag}[name='{attrs['name']}']"
        self._element_counter += 1
        return f"{tag}[data-flowscope-generated='{self._element_counter}']"

    def _label_for(self, tag: str, attrs: dict[str, str], *, fallback: str) -> str:
        for key in ("aria-label", "title", "id", "name"):
            value = compact_text(attrs.get(key, ""))
            if value:
                return value
        return fallback if tag else fallback

    def _selector_for(self, attrs: dict[str, str]) -> str | None:
        if attrs.get("id"):
            return f"#{attrs['id']}"
        if attrs.get("name"):
            return f"[name='{attrs['name']}']"
        return None

    def _metadata_for(self, tag: str, attrs: dict[str, str]) -> dict[str, str]:
        metadata: dict[str, str] = {"tag": tag}
        for key in ("type", "name", "placeholder", "aria-label", "title"):
            value = compact_text(attrs.get(key, ""))
            if value:
                metadata[key.replace("-", "_")] = value
        return metadata

    def _is_interactable(self, tag: str, role: object, enabled: bool, visible: bool) -> bool:
        return enabled and visible and (tag in INTERACTABLE_TAGS or role in {"button", "link", "textbox", "tab"})

    def _should_capture_text(self, tag: str) -> bool:
        return tag in BLOCK_TAGS or tag in INTERACTABLE_TAGS or tag in {"dialog", "title"}

    def _should_capture_outcome(
        self,
        tag: str,
        role: str,
        text: str,
        child_text_count: int,
    ) -> bool:
        if not any(keyword in text.lower() for keyword in OUTCOME_KEYWORDS):
            return False
        if role == "dialog":
            return True
        return tag in OUTCOME_TAGS and child_text_count <= 1

"""Deterministic XML extraction helpers for Android perception."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from flowscope.schemas.core import Element, Platform

NAV_CLASSES = {
    "android.widget.BottomNavigationView",
    "androidx.appcompat.app.ActionBar",
    "android.widget.TabWidget",
    "com.google.android.material.bottomnavigation.BottomNavigationView",
}
DIALOG_CLASSES = {
    "android.app.Dialog",
    "android.widget.PopupWindow",
    "android.widget.Toast",
    "androidx.appcompat.app.AlertDialog",
}
WEBVIEW_CLASSES = {"android.webkit.WebView", "androidx.webkit.WebView"}
PERMISSION_KEYWORDS = {"allow", "deny", "permission", "while using the app", "only this time"}
OUTCOME_KEYWORDS = {"saved", "success", "confirmed", "error", "failed", "retry"}


def compact_text(value: str | None) -> str:
    """Normalize whitespace from XML attributes."""

    if not value:
        return ""
    return " ".join(value.split())


class AndroidXmlExtractor:
    """Parses Android UI hierarchy XML into normalized perception signals."""

    def __init__(self, xml_source: str) -> None:
        self.root = ET.fromstring(xml_source)
        self.elements: list[Element] = []
        self.visible_text: list[str] = []
        self.forms_detected: list[str] = []
        self.nav_regions: list[str] = []
        self.dialogs_detected: list[str] = []
        self.outcome_signals: list[str] = []
        self.webview_detected = False

    def extract(self) -> None:
        """Walk the XML tree and populate normalized outputs."""

        for index, node in enumerate(self.root.iter()):
            self._process_node(node, index)

    def _process_node(self, node: ET.Element, index: int) -> None:
        class_name = compact_text(node.attrib.get("class"))
        text = compact_text(node.attrib.get("text"))
        content_desc = compact_text(node.attrib.get("content-desc"))
        resource_id = compact_text(node.attrib.get("resource-id"))
        role_text = text or content_desc
        clickable = node.attrib.get("clickable", "false") == "true"
        focusable = node.attrib.get("focusable", "false") == "true"
        enabled = node.attrib.get("enabled", "true") != "false"
        visible = node.attrib.get("displayed", "true") != "false"
        hint_text = compact_text(node.attrib.get("hint"))

        if role_text and role_text not in self.visible_text:
            self.visible_text.append(role_text)

        element = Element(
            element_id=resource_id or f"android-node-{index}",
            platform=Platform.ANDROID,
            role=class_name or None,
            text=role_text or None,
            interactable=visible and enabled and (clickable or focusable),
            visible=visible,
            enabled=enabled,
            resource_id=resource_id or None,
            metadata={
                "class": class_name,
                "content_desc": content_desc,
                "hint": hint_text,
            },
        )
        self.elements.append(element)

        lowered = f"{class_name} {role_text}".lower()
        if class_name in NAV_CLASSES or "navigation" in lowered or "tab" in lowered:
            self._append_unique(self.nav_regions, role_text or class_name or "navigation")
        if class_name in DIALOG_CLASSES or "dialog" in lowered or "sheet" in lowered:
            self._append_unique(self.dialogs_detected, role_text or class_name or "dialog")
        if class_name in WEBVIEW_CLASSES:
            self.webview_detected = True
            self._append_unique(self.nav_regions, "webview")
        if self._is_form_control(class_name):
            self._append_unique(self.forms_detected, resource_id or class_name or "input")
        if any(keyword in lowered for keyword in PERMISSION_KEYWORDS):
            self._append_unique(self.dialogs_detected, role_text or "permission prompt")
        if any(keyword in lowered for keyword in OUTCOME_KEYWORDS):
            self._append_unique(self.outcome_signals, role_text or class_name)

    def _is_form_control(self, class_name: str) -> bool:
        return any(token in class_name.lower() for token in ("edittext", "textfield", "spinner", "checkbox", "switch"))

    def _append_unique(self, target: list[str], value: str) -> None:
        normalized = compact_text(value)
        if normalized and normalized not in target:
            target.append(normalized)

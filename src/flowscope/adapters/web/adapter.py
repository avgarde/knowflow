"""Playwright-backed web adapter."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, cast

from flowscope.schemas.core import ActionType, ConcreteAction, Element, Platform, RawObservation, TargetConfig
from flowscope.storage import ArtifactManager

INTERACTABLE_QUERY = """
() => {
    const nodes = Array.from(
    document.querySelectorAll(
      'a[href], button, input, select, textarea, summary, [role="button"], [role="link"], [tabindex]'
    )
  );
  return nodes.map((node, index) => {
    const rect = node.getBoundingClientRect();
    const role = node.getAttribute('role') || node.tagName.toLowerCase();
    const text = (node.innerText || node.value || node.getAttribute('aria-label') || '').trim();
    const inputType = node.getAttribute('type') || '';
    const placeholder = node.getAttribute('placeholder') || '';
    const ariaLabel = node.getAttribute('aria-label') || '';
    const name = node.getAttribute('name') || '';
    const tag = node.tagName.toLowerCase();
    const enabled = !(node.disabled || node.getAttribute('aria-disabled') === 'true');
    const visible = rect.width > 0 && rect.height > 0;
    const elementId = node.id ? `#${node.id}` : `[data-flowscope-id="${index}"]`;
    if (!node.id) {
      node.setAttribute('data-flowscope-id', String(index));
    }
    return {
      element_id: elementId,
      role,
      text,
      interactable: enabled && visible,
      visible,
      enabled,
      css_selector: elementId,
      metadata: {
        tag,
        input_type: inputType,
        placeholder,
        aria_label: ariaLabel,
        name,
      },
    };
  });
}
"""


class PageLike(Protocol):
    """Subset of Playwright page APIs used by the adapter."""

    url: str

    def goto(self, url: str, wait_until: str = "load") -> None:
        """Navigate to a URL."""

    def content(self) -> str:
        """Return the page DOM HTML."""

    def title(self) -> str:
        """Return the current page title."""

    def screenshot(self, path: str, full_page: bool = True) -> None:
        """Write a screenshot to disk."""

    def evaluate(self, expression: str) -> Any:
        """Evaluate JavaScript in the page context."""

    def click(self, selector: str) -> None:
        """Click a selector."""

    def fill(self, selector: str, value: str) -> None:
        """Fill an input selector."""

    def wait_for_timeout(self, timeout_ms: int) -> None:
        """Wait for a number of milliseconds."""

    def go_back(self, wait_until: str = "load") -> None:
        """Navigate back in history."""

    def reload(self, wait_until: str = "load") -> None:
        """Reload the page."""

    def on(self, event_name: str, handler: Callable[[Any], None]) -> None:
        """Register an event handler."""


class BrowserContextLike(Protocol):
    """Subset of Playwright browser context APIs used by the adapter."""

    def new_page(self) -> PageLike:
        """Create a new page."""

    def close(self) -> None:
        """Close the context."""


class BrowserLike(Protocol):
    """Subset of Playwright browser APIs used by the adapter."""

    def new_context(self) -> BrowserContextLike:
        """Create a new browser context."""

    def close(self) -> None:
        """Close the browser."""


class PlaywrightLauncher(Protocol):
    """Subset of the sync Playwright launcher interface."""

    @property
    def chromium(self) -> Any:
        """Chromium launcher namespace."""

    def stop(self) -> None:
        """Stop the Playwright runtime."""


def default_playwright_factory() -> PlaywrightLauncher:
    """Lazily import Playwright only when a real browser session is needed."""

    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "Web runtime dependency missing: install it in this environment with "
            "`./bin/pip install -e '.[web]'` or "
            "`./bin/pip install playwright`."
        ) from exc

    return cast(PlaywrightLauncher, sync_playwright().start())


class WebAdapter:
    """Platform adapter implementation for web targets using Playwright."""

    def __init__(
        self,
        *,
        artifact_manager: ArtifactManager | None = None,
        run_id: str | None = None,
        playwright_factory: Callable[[], PlaywrightLauncher] | None = None,
        headless: bool = True,
    ) -> None:
        self.artifact_manager = artifact_manager
        self.run_id = run_id
        self.playwright_factory = playwright_factory or default_playwright_factory
        self.headless = headless
        self._playwright: PlaywrightLauncher | None = None
        self._browser: BrowserLike | None = None
        self._context: BrowserContextLike | None = None
        self._page: PageLike | None = None
        self._network_summary: dict[str, str] = {}

    def launch(self, target: TargetConfig) -> None:
        """Launch a browser session for a web target."""

        if target.platform is not Platform.WEB:
            raise ValueError("WebAdapter only supports web targets")

        self._playwright = self.playwright_factory()
        self._browser = cast(BrowserLike, self._playwright.chromium.launch(headless=self.headless))
        self._context = self._browser.new_context()
        self._page = self._context.new_page()
        self._page.on("response", self._record_response)

        if target.start_url is not None:
            self.goto(target.start_url)

    def goto(self, destination: str) -> None:
        """Navigate to a URL."""

        page = self._require_page()
        page.goto(destination, wait_until="load")

    def capture_observation(self, observation_id: str) -> RawObservation:
        """Capture a DOM snapshot, screenshot, URL, title, and network summary."""

        page = self._require_page()
        screenshot_path: str | None = None
        if self.artifact_manager is not None and self.run_id is not None:
            screenshot_path = self.artifact_manager.write_bytes(
                self.run_id,
                "screenshots",
                f"{observation_id}.png",
                self._capture_screenshot_bytes(page, observation_id),
            )

        return RawObservation(
            observation_id=observation_id,
            platform=Platform.WEB,
            screenshot_path=screenshot_path,
            dom_html=page.content(),
            url=page.url,
            title=page.title(),
            network_summary=dict(self._network_summary) if self._network_summary else None,
        )

    def list_interactable_handles(self) -> list[Element]:
        """List visible interactable elements from the current DOM."""

        page = self._require_page()
        raw_elements = cast(list[dict[str, Any]], page.evaluate(INTERACTABLE_QUERY))
        return [
            Element(
                element_id=str(raw_element["element_id"]),
                platform=Platform.WEB,
                role=cast(str | None, raw_element.get("role")),
                text=cast(str | None, raw_element.get("text")),
                interactable=bool(raw_element["interactable"]),
                visible=bool(raw_element["visible"]),
                enabled=bool(raw_element["enabled"]),
                css_selector=cast(str | None, raw_element.get("css_selector")),
                metadata=cast(dict[str, str], raw_element.get("metadata", {})),
            )
            for raw_element in raw_elements
        ]

    def execute(self, action: ConcreteAction) -> bool:
        """Execute a web action against the current page."""

        page = self._require_page()
        try:
            if action.action_type in {ActionType.CLICK, ActionType.TAP}:
                page.click(self._require_selector(action))
            elif action.action_type is ActionType.TYPE:
                page.fill(self._require_selector(action), action.value or "")
            elif action.action_type in {ActionType.SCROLL, ActionType.SWIPE}:
                delta_y = action.metadata.get("delta_y", "800")
                page.evaluate(f"window.scrollBy(0, {int(delta_y)})")
            elif action.action_type is ActionType.WAIT:
                timeout_ms = int(action.metadata.get("timeout_ms", "1000"))
                page.wait_for_timeout(timeout_ms)
            elif action.action_type in {ActionType.NAVIGATE_BACK, ActionType.BACK}:
                page.go_back(wait_until="load")
            else:
                return False
        except Exception:
            return False
        return True

    def recover(self) -> bool:
        """Attempt a simple page reload as a bounded recovery strategy."""

        page = self._require_page()
        try:
            page.reload(wait_until="load")
        except Exception:
            return False
        return True

    def close(self) -> None:
        """Close page resources in reverse order."""

        if self._context is not None:
            self._context.close()
        if self._browser is not None:
            self._browser.close()
        if self._playwright is not None:
            self._playwright.stop()
        self._context = None
        self._browser = None
        self._page = None
        self._playwright = None

    def _capture_screenshot_bytes(self, page: PageLike, observation_id: str) -> bytes:
        """Capture a screenshot via a temporary path before artifact storage."""

        if self.artifact_manager is None:
            return b""

        temp_dir = self.artifact_manager.ensure_category_dir(self.run_id or "run", "tmp")
        temp_path = temp_dir / f"{observation_id}.png"
        page.screenshot(path=str(temp_path), full_page=True)
        screenshot_bytes = temp_path.read_bytes()
        temp_path.unlink(missing_ok=True)
        return screenshot_bytes

    def _record_response(self, response: Any) -> None:
        """Record a coarse network status summary."""

        status = str(getattr(response, "status", "unknown"))
        current = int(self._network_summary.get(status, "0"))
        self._network_summary[status] = str(current + 1)

    def _require_page(self) -> PageLike:
        if self._page is None:
            raise RuntimeError("WebAdapter has not been launched")
        return self._page

    def _require_selector(self, action: ConcreteAction) -> str:
        selector = action.target_element_id
        if selector is None:
            raise ValueError("Web actions require a target element selector")
        return selector

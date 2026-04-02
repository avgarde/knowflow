"""Web adapter tests using fakes instead of a real browser."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flowscope.adapters.web import WebAdapter
from flowscope.schemas.core import ActionType, ConcreteAction, Platform, TargetConfig
from flowscope.storage import ArtifactManager


class FakeResponse:
    """Simple fake network response."""

    def __init__(self, status: int) -> None:
        self.status = status


class FakePage:
    """Fake Playwright page for adapter tests."""

    def __init__(self) -> None:
        self.url = "about:blank"
        self.last_goto: str | None = None
        self.clicked: list[str] = []
        self.filled: list[tuple[str, str]] = []
        self.timeouts: list[int] = []
        self.evaluations: list[str] = []
        self.reloaded = False
        self.went_back = False
        self._handler: Any = None

    def goto(self, url: str, wait_until: str = "load") -> None:
        self.url = url
        self.last_goto = url

    def content(self) -> str:
        return "<html><body><button id='search'>Search</button></body></html>"

    def title(self) -> str:
        return "Travel Mini"

    def screenshot(self, path: str, full_page: bool = True) -> None:
        Path(path).write_bytes(b"image-bytes")

    def evaluate(self, expression: str) -> Any:
        self.evaluations.append(expression)
        if "window.scrollBy" in expression:
            return None
        return [
            {
                "element_id": "#search",
                "role": "button",
                "text": "Search",
                "interactable": True,
                "visible": True,
                "enabled": True,
                "css_selector": "#search",
            }
        ]

    def click(self, selector: str) -> None:
        self.clicked.append(selector)

    def fill(self, selector: str, value: str) -> None:
        self.filled.append((selector, value))

    def wait_for_timeout(self, timeout_ms: int) -> None:
        self.timeouts.append(timeout_ms)

    def go_back(self, wait_until: str = "load") -> None:
        self.went_back = True

    def reload(self, wait_until: str = "load") -> None:
        self.reloaded = True

    def on(self, event_name: str, handler: Any) -> None:
        if event_name == "response":
            self._handler = handler

    def emit_response(self, status: int) -> None:
        if self._handler is not None:
            self._handler(FakeResponse(status))


class FakeContext:
    """Fake browser context."""

    def __init__(self, page: FakePage) -> None:
        self.page = page
        self.closed = False

    def new_page(self) -> FakePage:
        return self.page

    def close(self) -> None:
        self.closed = True


class FakeBrowser:
    """Fake browser."""

    def __init__(self, context: FakeContext) -> None:
        self.context = context
        self.closed = False

    def new_context(self) -> FakeContext:
        return self.context

    def close(self) -> None:
        self.closed = True


class FakeChromium:
    """Fake Chromium launcher."""

    def __init__(self, browser: FakeBrowser) -> None:
        self.browser = browser

    def launch(self, headless: bool = True) -> FakeBrowser:
        return self.browser


class FakePlaywright:
    """Fake Playwright launcher root."""

    def __init__(self, browser: FakeBrowser) -> None:
        self.chromium = FakeChromium(browser)
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True


def make_adapter(tmp_path: Path) -> tuple[WebAdapter, FakePage, FakePlaywright]:
    """Create a web adapter wired to fake browser objects."""

    page = FakePage()
    context = FakeContext(page)
    browser = FakeBrowser(context)
    playwright = FakePlaywright(browser)
    adapter = WebAdapter(
        artifact_manager=ArtifactManager(tmp_path / "artifacts"),
        run_id="run-1",
        playwright_factory=lambda: playwright,
    )
    return adapter, page, playwright


def test_web_adapter_launch_and_capture_observation(tmp_path: Path) -> None:
    adapter, page, _ = make_adapter(tmp_path)

    adapter.launch(TargetConfig(app_id="travel-mini", platform=Platform.WEB, start_url="https://example.test"))
    page.emit_response(200)
    observation = adapter.capture_observation("obs-1")

    assert page.last_goto == "https://example.test"
    assert observation.url == "https://example.test"
    assert observation.title == "Travel Mini"
    assert observation.screenshot_path == "run-1/screenshots/obs-1.png"
    assert observation.network_summary == {"200": "1"}


def test_web_adapter_lists_interactable_handles(tmp_path: Path) -> None:
    adapter, _, _ = make_adapter(tmp_path)

    adapter.launch(TargetConfig(app_id="travel-mini", platform=Platform.WEB))
    handles = adapter.list_interactable_handles()

    assert len(handles) == 1
    assert handles[0].css_selector == "#search"
    assert handles[0].interactable is True


def test_web_adapter_executes_supported_actions(tmp_path: Path) -> None:
    adapter, page, _ = make_adapter(tmp_path)
    adapter.launch(TargetConfig(app_id="travel-mini", platform=Platform.WEB))

    assert adapter.execute(
        ConcreteAction(action_id="act-1", action_type=ActionType.CLICK, target_element_id="#search")
    )
    assert adapter.execute(
        ConcreteAction(
            action_id="act-2",
            action_type=ActionType.TYPE,
            target_element_id="#query",
            value="delhi",
        )
    )
    assert adapter.execute(
        ConcreteAction(
            action_id="act-3",
            action_type=ActionType.SCROLL,
            metadata={"delta_y": "600"},
        )
    )
    assert adapter.execute(
        ConcreteAction(
            action_id="act-4",
            action_type=ActionType.WAIT,
            metadata={"timeout_ms": "250"},
        )
    )
    assert adapter.execute(
        ConcreteAction(action_id="act-5", action_type=ActionType.NAVIGATE_BACK)
    )

    assert page.clicked == ["#search"]
    assert page.filled == [("#query", "delhi")]
    assert any("window.scrollBy" in expression for expression in page.evaluations)
    assert page.timeouts == [250]
    assert page.went_back is True


def test_web_adapter_recover_and_close(tmp_path: Path) -> None:
    adapter, page, playwright = make_adapter(tmp_path)
    adapter.launch(TargetConfig(app_id="travel-mini", platform=Platform.WEB))

    assert adapter.recover() is True
    adapter.close()

    assert page.reloaded is True
    assert playwright.stopped is True


def test_web_adapter_rejects_non_web_targets(tmp_path: Path) -> None:
    adapter, _, _ = make_adapter(tmp_path)

    try:
        adapter.launch(TargetConfig(app_id="shop-android", platform=Platform.ANDROID))
    except ValueError as exc:
        assert "web targets" in str(exc)
    else:
        raise AssertionError("Expected non-web target rejection")

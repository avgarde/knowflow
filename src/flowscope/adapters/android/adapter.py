"""Appium-backed Android adapter."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, cast

from flowscope.adapters.android.helpers import AndroidExplorationHelper
from flowscope.perception.android.frontend import AndroidPerceptionFrontend
from flowscope.schemas.core import ActionType, ConcreteAction, Element, Platform, RawObservation, TargetConfig
from flowscope.storage import ArtifactManager

CONTAINER_CLASSES = {
    "android.widget.framelayout",
    "android.widget.linearlayout",
    "android.widget.relativelayout",
    "android.widget.scrollview",
    "androidx.recyclerview.widget.recyclerview",
    "androidx.viewpager.widget.viewpager",
}
SYSTEM_BACK_TARGET = "__android_back__"


class AndroidElementLike(Protocol):
    """Subset of Appium element APIs used by the adapter."""

    @property
    def text(self) -> str:
        """Visible text for the element."""

    def get_attribute(self, name: str) -> str | None:
        """Read an element attribute."""

    def click(self) -> None:
        """Tap the element."""

    def send_keys(self, value: str) -> None:
        """Type into the element."""


class AndroidDriverLike(Protocol):
    """Subset of Appium driver APIs used by the adapter."""

    current_package: str
    current_activity: str

    @property
    def page_source(self) -> str:
        """Current XML hierarchy."""

    def find_elements(self, by: str, value: str) -> list[AndroidElementLike]:
        """Find visible elements."""

    def find_element(self, by: str, value: str) -> AndroidElementLike:
        """Find a single element."""

    def get_screenshot_as_file(self, filename: str) -> bool:
        """Write a screenshot to a file."""

    def press_keycode(self, keycode: int) -> None:
        """Press an Android keycode."""

    def swipe(self, start_x: int, start_y: int, end_x: int, end_y: int, duration: int) -> None:
        """Perform a swipe gesture."""

    def implicitly_wait(self, seconds: float) -> None:
        """Wait for a bounded amount of time."""

    def reset(self) -> None:
        """Reset the app under test."""

    def quit(self) -> None:
        """Close the session."""


class AppiumDriverFactory(Protocol):
    """Factory for creating Android driver sessions."""

    def __call__(self, target: TargetConfig) -> AndroidDriverLike:
        """Create a driver for the target."""


def default_appium_driver_factory(target: TargetConfig) -> AndroidDriverLike:
    """Lazily import Appium only when a real driver session is needed."""

    try:
        from appium import webdriver
        from appium.options.android import UiAutomator2Options
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "Android runtime dependency missing: install it in this environment with "
            "`./bin/pip install -e '.[android]'` or "
            "`./bin/pip install Appium-Python-Client`."
        ) from exc

    options = UiAutomator2Options()
    if target.device_name is not None:
        options.set_capability("deviceName", target.device_name)
    if target.os_version is not None:
        options.set_capability("platformVersion", target.os_version)
    if target.app_package is not None:
        options.set_capability("appPackage", target.app_package)
    if target.app_activity is not None:
        options.set_capability("appActivity", target.app_activity)
    options.set_capability("automationName", "UiAutomator2")
    options.set_capability("platformName", "Android")
    return cast(
        AndroidDriverLike,
        webdriver.Remote("http://127.0.0.1:4723", options=options),
    )


class AndroidAdapter:
    """Platform adapter implementation for Android targets using Appium."""

    def __init__(
        self,
        *,
        artifact_manager: ArtifactManager | None = None,
        run_id: str | None = None,
        driver_factory: AppiumDriverFactory | None = None,
    ) -> None:
        self.artifact_manager = artifact_manager
        self.run_id = run_id
        self.driver_factory = driver_factory or default_appium_driver_factory
        self._driver: AndroidDriverLike | None = None
        self._helper = AndroidExplorationHelper()
        self._perception = AndroidPerceptionFrontend()

    def launch(self, target: TargetConfig) -> None:
        """Launch an Android session for the target app."""

        if target.platform is not Platform.ANDROID:
            raise ValueError("AndroidAdapter only supports android targets")
        self._driver = self.driver_factory(target)
        # The Appium session capabilities already include appPackage/appActivity
        # when provided, so session creation is the launch step.

    def goto(self, destination: str) -> None:
        """Android adapters do not support generic goto destinations."""

        raise NotImplementedError("AndroidAdapter does not support generic goto")

    def reset(self) -> bool:
        """Reset the app under test."""

        driver = self._require_driver()
        try:
            driver.reset()
        except Exception:
            return False
        return True

    def capture_observation(self, observation_id: str) -> RawObservation:
        """Capture screenshot, package/activity, and XML hierarchy."""

        driver = self._require_driver()
        screenshot_path: str | None = None
        if self.artifact_manager is not None and self.run_id is not None:
            screenshot_path = self.artifact_manager.write_bytes(
                self.run_id,
                "screenshots",
                f"{observation_id}.png",
                self._capture_screenshot_bytes(driver, observation_id),
            )

        return RawObservation(
            observation_id=observation_id,
            platform=Platform.ANDROID,
            screenshot_path=screenshot_path,
            view_hierarchy_xml=driver.page_source,
            url=f"{driver.current_package}/{driver.current_activity}",
            title=driver.current_activity,
        )

    def list_interactable_handles(self) -> list[Element]:
        """List clickable or focusable elements from the current hierarchy."""

        driver = self._require_driver()
        raw_elements = driver.find_elements("xpath", "//*[@clickable='true' or @focusable='true']")
        elements: list[Element] = []
        for index, raw in enumerate(raw_elements):
            resource_id = raw.get_attribute("resource-id")
            class_name = raw.get_attribute("class")
            content_desc = raw.get_attribute("content-desc")
            hint_text = raw.get_attribute("hint")
            text_value = raw.text or content_desc or hint_text or None
            enabled = (raw.get_attribute("enabled") or "true").lower() != "false"
            visible = (raw.get_attribute("displayed") or "true").lower() != "false"
            if self._should_skip_android_container(
                class_name=class_name,
                text_value=text_value,
                resource_id=resource_id,
            ):
                continue
            element_id = resource_id or f"android-element-{index}"
            elements.append(
                Element(
                    element_id=element_id,
                    platform=Platform.ANDROID,
                    role=class_name,
                    text=text_value,
                    interactable=enabled and visible,
                    visible=visible,
                    enabled=enabled,
                    css_selector=f"(//*[@clickable='true' or @focusable='true'])[{index + 1}]",
                    resource_id=resource_id,
                    metadata={
                        "class": class_name or "",
                        "content_desc": content_desc or "",
                        "hint": hint_text or "",
                    },
                )
            )
        if elements:
            return elements
        if self._should_offer_back_navigation(driver):
            return [
                Element(
                    element_id=SYSTEM_BACK_TARGET,
                    platform=Platform.ANDROID,
                    role="system-back",
                    text="Back",
                    interactable=True,
                    visible=True,
                    enabled=True,
                    metadata={"action_type": ActionType.BACK.value},
                )
            ]
        return elements

    def execute(self, action: ConcreteAction) -> bool:
        """Execute a supported Android action."""

        driver = self._require_driver()
        try:
            if action.target_element_id == SYSTEM_BACK_TARGET:
                driver.press_keycode(4)
                return True
            if action.action_type in {ActionType.TAP, ActionType.CLICK}:
                self._find_target(driver, action).click()
            elif action.action_type is ActionType.TYPE:
                self._find_target(driver, action).send_keys(action.value or "")
            elif action.action_type in {ActionType.SWIPE, ActionType.SCROLL}:
                start_x = int(action.metadata.get("start_x", "500"))
                start_y = int(action.metadata.get("start_y", "1400"))
                end_x = int(action.metadata.get("end_x", "500"))
                end_y = int(action.metadata.get("end_y", "400"))
                duration = int(action.metadata.get("duration_ms", "300"))
                driver.swipe(start_x, start_y, end_x, end_y, duration)
            elif action.action_type in {ActionType.BACK, ActionType.NAVIGATE_BACK}:
                driver.press_keycode(4)
            elif action.action_type is ActionType.WAIT:
                timeout_ms = int(action.metadata.get("timeout_ms", "1000"))
                driver.implicitly_wait(timeout_ms / 1000)
            else:
                return False
        except Exception:
            return False
        return True

    def recover(self) -> bool:
        """Attempt bounded Android recovery via back then reset."""

        try:
            observation = self.capture_observation("android-recover")
            perceived = self._perception.perceive(observation)
            plan = self._helper.choose_recovery_plan(perceived)
            if "webview" in " ".join(perceived.nav_regions).lower():
                self._helper.record_webview_context(
                    state_id=perceived.raw_state_id,
                    trigger="back_stack_recovery",
                )
            if plan.action is None:
                return False
            return self.execute(plan.action)
        except Exception:
            return self.reset()

    def create_scroll_to_reveal_action(self, *, state_id: str) -> ConcreteAction:
        """Expose deterministic scroll-to-reveal generation for Android exploration."""

        return self._helper.scroll_to_reveal_action(state_id=state_id)

    def recorded_webview_contexts(self) -> list[str]:
        """Return recorded webview hook summaries."""

        return [f"{record.state_id}:{record.trigger}" for record in self._helper.webview_records()]

    def close(self) -> None:
        """Close the Android driver session."""

        if self._driver is not None:
            self._driver.quit()
        self._driver = None

    def _capture_screenshot_bytes(self, driver: AndroidDriverLike, observation_id: str) -> bytes:
        if self.artifact_manager is None:
            return b""
        temp_dir = self.artifact_manager.ensure_category_dir(self.run_id or "run", "tmp")
        temp_path = temp_dir / f"{observation_id}.png"
        driver.get_screenshot_as_file(str(temp_path))
        screenshot_bytes = temp_path.read_bytes()
        temp_path.unlink(missing_ok=True)
        return screenshot_bytes

    def _find_target(self, driver: AndroidDriverLike, action: ConcreteAction) -> AndroidElementLike:
        if action.target_element_id is None:
            raise ValueError("Android actions require a target element id")
        target = action.target_element_id
        if target.startswith("/") or target.startswith("("):
            return driver.find_element("xpath", target)
        if target.startswith("xpath="):
            return driver.find_element("xpath", target.removeprefix("xpath="))
        return driver.find_element("id", target)

    def _should_skip_android_container(
        self,
        *,
        class_name: str | None,
        text_value: str | None,
        resource_id: str | None,
    ) -> bool:
        normalized_class = (class_name or "").lower()
        return normalized_class in CONTAINER_CLASSES and not text_value and not resource_id

    def _should_offer_back_navigation(self, driver: AndroidDriverLike) -> bool:
        activity = driver.current_activity.lower()
        xml = driver.page_source.lower()
        return "firstrun" in activity or "signin" in activity or "signin" in xml or "sync" in xml

    def _require_driver(self) -> AndroidDriverLike:
        if self._driver is None:
            raise RuntimeError("AndroidAdapter has not been launched")
        return self._driver

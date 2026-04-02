"""Android adapter tests using fakes instead of a real device."""

from __future__ import annotations

from pathlib import Path

from flowscope.adapters.android import AndroidAdapter
from flowscope.schemas.core import ActionType, ConcreteAction, Platform, TargetConfig
from flowscope.storage import ArtifactManager


class FakeAndroidElement:
    """Fake Appium element."""

    def __init__(
        self,
        *,
        resource_id: str,
        text: str = "",
        class_name: str = "android.widget.Button",
        content_desc: str = "",
        hint: str = "",
    ) -> None:
        self._resource_id = resource_id
        self._text = text
        self._class_name = class_name
        self._content_desc = content_desc
        self._hint = hint
        self.clicked = False
        self.typed: list[str] = []

    @property
    def text(self) -> str:
        return self._text

    def get_attribute(self, name: str) -> str | None:
        mapping = {
            "resource-id": self._resource_id,
            "class": self._class_name,
            "content-desc": self._content_desc,
            "hint": self._hint,
            "enabled": "true",
            "displayed": "true",
        }
        return mapping.get(name)

    def click(self) -> None:
        self.clicked = True

    def send_keys(self, value: str) -> None:
        self.typed.append(value)


class FakeAndroidDriver:
    """Fake Appium driver."""

    def __init__(self) -> None:
        self.current_package = "com.example.travel"
        self.current_activity = ".MainActivity"
        self.page_source = "<hierarchy><node text='Search'/></hierarchy>"
        self.elements = {
            "search_button": FakeAndroidElement(resource_id="search_button", text="Search"),
            "input_origin": FakeAndroidElement(resource_id="input_origin", text="", class_name="android.widget.EditText"),
        }
        self.xpath_elements = {
            "(//*[@clickable='true' or @focusable='true'])[1]": self.elements["search_button"],
            "(//*[@clickable='true' or @focusable='true'])[2]": self.elements["input_origin"],
        }
        self.keycodes: list[int] = []
        self.swipes: list[tuple[int, int, int, int, int]] = []
        self.waits: list[float] = []
        self.reset_called = False
        self.quit_called = False

    def find_elements(self, by: str, value: str) -> list[FakeAndroidElement]:
        return list(self.elements.values())

    def find_element(self, by: str, value: str) -> FakeAndroidElement:
        if by == "xpath":
            return self.xpath_elements[value]
        return self.elements[value]

    def get_screenshot_as_file(self, filename: str) -> bool:
        Path(filename).write_bytes(b"android-shot")
        return True

    def press_keycode(self, keycode: int) -> None:
        self.keycodes.append(keycode)

    def swipe(self, start_x: int, start_y: int, end_x: int, end_y: int, duration: int) -> None:
        self.swipes.append((start_x, start_y, end_x, end_y, duration))

    def implicitly_wait(self, seconds: float) -> None:
        self.waits.append(seconds)

    def reset(self) -> None:
        self.reset_called = True

    def quit(self) -> None:
        self.quit_called = True


def make_adapter(tmp_path: Path) -> tuple[AndroidAdapter, FakeAndroidDriver]:
    driver = FakeAndroidDriver()
    adapter = AndroidAdapter(
        artifact_manager=ArtifactManager(tmp_path / "artifacts"),
        run_id="run-android",
        driver_factory=lambda target: driver,
    )
    return adapter, driver


def test_android_adapter_launch_and_capture_observation(tmp_path: Path) -> None:
    adapter, driver = make_adapter(tmp_path)
    adapter.launch(
        TargetConfig(
            app_id="travel-android",
            platform=Platform.ANDROID,
            app_package="com.example.travel",
            app_activity=".MainActivity",
        )
    )

    observation = adapter.capture_observation("obs-1")

    assert observation.platform is Platform.ANDROID
    assert observation.view_hierarchy_xml is not None
    assert observation.screenshot_path == "run-android/screenshots/obs-1.png"


def test_android_adapter_lists_interactable_handles(tmp_path: Path) -> None:
    adapter, _ = make_adapter(tmp_path)
    adapter.launch(TargetConfig(app_id="travel-android", platform=Platform.ANDROID))

    handles = adapter.list_interactable_handles()

    assert len(handles) == 2
    assert handles[0].platform is Platform.ANDROID
    assert handles[0].css_selector == "(//*[@clickable='true' or @focusable='true'])[1]"


def test_android_adapter_executes_supported_actions(tmp_path: Path) -> None:
    adapter, driver = make_adapter(tmp_path)
    adapter.launch(TargetConfig(app_id="travel-android", platform=Platform.ANDROID))

    assert adapter.execute(
        ConcreteAction(action_id="a1", action_type=ActionType.TAP, target_element_id="search_button")
    )
    assert adapter.execute(
        ConcreteAction(
            action_id="a2",
            action_type=ActionType.TYPE,
            target_element_id="input_origin",
            value="Delhi",
        )
    )
    assert adapter.execute(
        ConcreteAction(
            action_id="a3",
            action_type=ActionType.SWIPE,
            metadata={"start_x": "10", "start_y": "20", "end_x": "30", "end_y": "40", "duration_ms": "250"},
        )
    )
    assert adapter.execute(ConcreteAction(action_id="a4", action_type=ActionType.BACK))
    assert adapter.execute(
        ConcreteAction(action_id="a5", action_type=ActionType.WAIT, metadata={"timeout_ms": "500"})
    )

    assert driver.elements["search_button"].clicked is True
    assert driver.elements["input_origin"].typed == ["Delhi"]
    assert driver.swipes == [(10, 20, 30, 40, 250)]
    assert driver.keycodes == [4]
    assert driver.waits == [0.5]


def test_android_adapter_executes_xpath_fallback_targets(tmp_path: Path) -> None:
    adapter, driver = make_adapter(tmp_path)
    adapter.launch(TargetConfig(app_id="travel-android", platform=Platform.ANDROID))

    assert adapter.execute(
        ConcreteAction(
            action_id="a6",
            action_type=ActionType.TAP,
            target_element_id="(//*[@clickable='true' or @focusable='true'])[1]",
        )
    )

    assert driver.elements["search_button"].clicked is True


def test_android_adapter_recover_reset_and_close(tmp_path: Path) -> None:
    adapter, driver = make_adapter(tmp_path)
    adapter.launch(TargetConfig(app_id="travel-android", platform=Platform.ANDROID))

    assert adapter.recover() is True
    assert adapter.reset() is True
    adapter.close()

    assert driver.keycodes == [4]
    assert driver.reset_called is True
    assert driver.quit_called is True


def test_android_adapter_rejects_non_android_targets(tmp_path: Path) -> None:
    adapter, _ = make_adapter(tmp_path)

    try:
        adapter.launch(TargetConfig(app_id="travel-web", platform=Platform.WEB))
    except ValueError as exc:
        assert "android targets" in str(exc)
    else:
        raise AssertionError("Expected non-android target rejection")


def test_android_adapter_filters_container_only_handles_and_offers_system_back(tmp_path: Path) -> None:
    driver = FakeAndroidDriver()
    driver.current_activity = "org.chromium.chrome.browser.firstrun.FirstRunActivity"
    driver.page_source = "<hierarchy><node text='Sign in to Chrome'/></hierarchy>"
    driver.elements = {
        "container_1": FakeAndroidElement(resource_id="", text="", class_name="android.widget.ScrollView"),
        "container_2": FakeAndroidElement(resource_id="", text="", class_name="androidx.recyclerview.widget.RecyclerView"),
    }
    adapter = AndroidAdapter(
        artifact_manager=ArtifactManager(tmp_path / "artifacts"),
        run_id="run-android",
        driver_factory=lambda target: driver,
    )
    adapter.launch(TargetConfig(app_id="chrome", platform=Platform.ANDROID))

    handles = adapter.list_interactable_handles()

    assert len(handles) == 1
    assert handles[0].element_id == "__android_back__"
    assert handles[0].metadata["action_type"] == "back"

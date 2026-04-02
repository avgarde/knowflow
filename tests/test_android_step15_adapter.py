"""Step 15 Android adapter integration tests."""

from pathlib import Path

from flowscope.adapters.android import AndroidAdapter
from flowscope.schemas.core import Platform, TargetConfig
from flowscope.storage import ArtifactManager


class FakeDriverStep15:
    """Driver fixture focused on recovery behavior."""

    def __init__(self) -> None:
        self.current_package = "com.example.travel"
        self.current_activity = ".MainActivity"
        self.page_source = """
        <hierarchy>
          <node class="android.app.Dialog" text="Allow location permission while using the app" displayed="true" />
          <node class="android.webkit.WebView" text="" displayed="true" />
        </hierarchy>
        """
        self.keycodes: list[int] = []
        self.swipes: list[tuple[int, int, int, int, int]] = []
        self.quit_called = False

    def find_elements(self, by: str, value: str):  # type: ignore[no-untyped-def]
        return []

    def find_element(self, by: str, value: str):  # type: ignore[no-untyped-def]
        raise KeyError(value)

    def get_screenshot_as_file(self, filename: str) -> bool:
        Path(filename).write_bytes(b"android-shot")
        return True

    def press_keycode(self, keycode: int) -> None:
        self.keycodes.append(keycode)

    def swipe(self, start_x: int, start_y: int, end_x: int, end_y: int, duration: int) -> None:
        self.swipes.append((start_x, start_y, end_x, end_y, duration))

    def implicitly_wait(self, seconds: float) -> None:
        return None

    def reset(self) -> None:
        return None

    def quit(self) -> None:
        self.quit_called = True


def test_android_adapter_exposes_scroll_to_reveal_and_records_webview_context(tmp_path: Path) -> None:
    driver = FakeDriverStep15()
    adapter = AndroidAdapter(
        artifact_manager=ArtifactManager(tmp_path / "artifacts"),
        run_id="run-15",
        driver_factory=lambda target: driver,
    )
    adapter.launch(TargetConfig(app_id="travel-android", platform=Platform.ANDROID))

    scroll_action = adapter.create_scroll_to_reveal_action(state_id="state-15")
    recovered = adapter.recover()
    records = adapter.recorded_webview_contexts()

    assert scroll_action.action_type.value == "swipe"
    assert recovered is True
    assert driver.keycodes == [4]
    assert records == ["android-recover:back_stack_recovery"]

"""Android discovery and CLI helper tests."""

from __future__ import annotations

import json
from pathlib import Path

from flowscope.runtime.android_discovery import AndroidDiscoveryService, format_apps, format_devices
from flowscope.runtime.cli import main


class FakeRunner:
    """Deterministic adb output fixture."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def __call__(self, args: list[str]) -> str:
        self.commands.append(args)
        command = tuple(args)
        if command == ("adb", "devices"):
            return "List of devices attached\nemulator-5554\tdevice\n"
        if command == ("adb", "-s", "emulator-5554", "shell", "getprop", "ro.build.version.release"):
            return "14\n"
        if command == (
            "adb",
            "-s",
            "emulator-5554",
            "shell",
            "cmd",
            "package",
            "query-activities",
            "--brief",
            "-a",
            "android.intent.action.MAIN",
            "-c",
            "android.intent.category.LAUNCHER",
        ):
            return "\n".join(
                [
                    "com.google.android.youtube/.app.honeycomb.Shell$HomeActivity",
                    "com.android.settings/.Settings",
                ]
            )
        if command == (
            "adb",
            "-s",
            "emulator-5554",
            "shell",
            "cmd",
            "package",
            "resolve-activity",
            "--brief",
            "com.google.android.youtube",
        ):
            return "\n".join(
                [
                    "priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true",
                    "com.google.android.youtube/.app.honeycomb.Shell$HomeActivity",
                ]
            )
        if command == ("adb", "-s", "emulator-5554", "shell", "dumpsys", "window"):
            return (
                "mCurrentFocus=Window{u0 com.google.android.youtube/"
                ".app.honeycomb.Shell$HomeActivity}"
            )
        raise AssertionError(f"Unexpected command: {args}")


def test_android_discovery_lists_devices_and_apps() -> None:
    discovery = AndroidDiscoveryService(runner=FakeRunner())

    devices = discovery.list_devices()
    apps = discovery.list_launchable_apps("emulator-5554")

    assert devices[0].serial == "emulator-5554"
    assert devices[0].os_version == "14"
    assert apps[0].package == "com.android.settings"
    assert apps[1].activity == ".app.honeycomb.Shell$HomeActivity"
    assert "emulator-5554" in format_devices(devices)
    assert "com.google.android.youtube" in format_apps(apps)


def test_android_discovery_writes_target_config(tmp_path: Path) -> None:
    discovery = AndroidDiscoveryService(runner=FakeRunner())
    output = discovery.write_target_config(
        serial="emulator-5554",
        package="com.google.android.youtube",
        activity=".app.honeycomb.Shell$HomeActivity",
        app_id="youtube-android",
        output_path=tmp_path / "youtube.json",
    )

    payload = json.loads(output.read_text(encoding="utf-8"))

    assert payload["app_package"] == "com.google.android.youtube"
    assert payload["app_activity"] == ".app.honeycomb.Shell$HomeActivity"
    assert payload["os_version"] == "14"


def test_android_cli_capture_current_writes_config(tmp_path: Path, monkeypatch) -> None:
    output = tmp_path / "current.json"
    runner = FakeRunner()

    monkeypatch.setattr("flowscope.runtime.cli.AndroidDiscoveryService", lambda: AndroidDiscoveryService(runner=runner))

    exit_code = main(
        [
            "android",
            "capture-current",
            "--device",
            "emulator-5554",
            "--app-id",
            "youtube-current",
            "--output",
            str(output),
        ]
    )

    payload = json.loads(output.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert payload["app_id"] == "youtube-current"
    assert payload["app_package"] == "com.google.android.youtube"

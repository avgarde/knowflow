"""Example target config validation tests."""

from __future__ import annotations

from pathlib import Path

from flowscope.schemas.core import Platform, TargetConfig


def test_example_target_configs_validate() -> None:
    examples_dir = Path("examples/targets")

    web_config = TargetConfig.model_validate_json(
        (examples_dir / "web_demo.json").read_text(encoding="utf-8")
    )
    android_config = TargetConfig.model_validate_json(
        (examples_dir / "android_demo.json").read_text(encoding="utf-8")
    )

    assert web_config.platform is Platform.WEB
    assert android_config.platform is Platform.ANDROID
    assert android_config.auth is not None
    assert android_config.auth.mode.value == "optional"

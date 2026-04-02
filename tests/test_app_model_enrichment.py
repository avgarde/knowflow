"""App-model external enrichment tests."""

from __future__ import annotations

import json
from pathlib import Path

from flowscope.appmodel import OllamaCompatibleAppModelEnricher
from flowscope.schemas.core import (
    AppModel,
    AppModelEnrichmentConfig,
    CanonicalState,
    EnrichmentProvider,
    Platform,
    RawObservation,
    ScreenArchetype,
    ScreenModel,
    TargetConfig,
)


def test_ollama_enricher_updates_low_confidence_screens_and_sends_images(tmp_path: Path) -> None:
    screenshot = tmp_path / "screen.png"
    screenshot.write_bytes(b"fake-image")
    observed_payloads: list[dict[str, object]] = []

    def fake_transport(payload: dict[str, object]) -> dict[str, object]:
        observed_payloads.append(payload)
        return {
            "message": {
                "content": json.dumps(
                    {
                        "label": "Google Search Results",
                        "archetype": "search_results",
                        "section_id": "discovery",
                        "confidence": 0.92,
                        "gate_type": None,
                    }
                )
            }
        }

    enricher = OllamaCompatibleAppModelEnricher(
        AppModelEnrichmentConfig(
            enabled=True,
            provider=EnrichmentProvider.OLLAMA,
            model="qwen2.5-vl:7b",
            max_screens=1,
            min_confidence_for_skip=0.9,
        ),
        transport=fake_transport,
    )
    app_model = AppModel(
        model_id="run:app-model",
        run_id="run",
        entry_state_id="run:state:0",
        screens=[
            ScreenModel(
                state_id="run:state:0",
                label="Results Screen",
                archetype=ScreenArchetype.UNKNOWN,
                section_id="general",
                confidence=0.4,
                inferred_from=["Results Screen"],
            )
        ],
    )
    observations = [
        RawObservation(
            observation_id="run:observation:0",
            platform=Platform.WEB,
            screenshot_path=str(screenshot),
            url="https://example.test/results",
            title="Results",
        )
    ]
    target = TargetConfig(app_id="browser", platform=Platform.WEB)

    enriched = enricher.enrich(
        app_model=app_model,
        target=target,
        states=[CanonicalState(state_id="run:state:0", fingerprint="fp-0", semantic_summary="Results Screen")],
        observations=observations,
    )

    assert enriched.screens[0].label == "Google Search Results"
    assert enriched.screens[0].archetype is ScreenArchetype.SEARCH_RESULTS
    assert "external:qwen2.5-vl:7b" in enriched.screens[0].inferred_from
    assert observed_payloads
    user_message = observed_payloads[0]["messages"][1]
    assert isinstance(user_message, dict)
    assert "images" in user_message

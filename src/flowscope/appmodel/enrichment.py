"""Optional external enrichment for inferred app models."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib import request

from pydantic import ValidationError

from flowscope.appmodel.inference import AppModelInferenceService
from flowscope.schemas.core import (
    AppModel,
    StrictModel,
    AppModelEnrichmentConfig,
    EnrichmentProvider,
    GateType,
    RawObservation,
    ScreenArchetype,
    ScreenModel,
    TargetConfig,
)


class ChatTransport(Protocol):
    """Protocol for an Ollama-compatible chat transport."""

    def __call__(self, payload: dict[str, object]) -> dict[str, object]:
        """Execute a chat request and return the parsed JSON response."""


class AppModelEnricher(Protocol):
    """Protocol for enriching inferred app models."""

    def enrich(
        self,
        *,
        app_model: AppModel,
        target: TargetConfig,
        states: list[object],
        observations: list[RawObservation],
    ) -> AppModel:
        """Return an enriched app model."""


class ScreenEnrichmentPayload(StrictModel):
    """Structured response expected back from the external model."""

    label: str
    archetype: ScreenArchetype
    section_id: str | None = None
    confidence: float
    gate_type: GateType | None = None


@dataclass
class OllamaChatClient:
    """Minimal Ollama-compatible HTTP client."""

    base_url: str
    timeout_seconds: float

    def chat(self, payload: dict[str, object]) -> dict[str, object]:
        endpoint = self.base_url.rstrip("/") + "/chat"
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(endpoint, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with request.urlopen(req, timeout=self.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))


class DeterministicAppModelEnricher:
    """No-op enricher used when external enrichment is disabled."""

    def enrich(
        self,
        *,
        app_model: AppModel,
        target: TargetConfig,
        states: list[object],
        observations: list[RawObservation],
    ) -> AppModel:
        return app_model


class OllamaCompatibleAppModelEnricher:
    """Enrich inferred screens through an Ollama-compatible chat endpoint."""

    def __init__(
        self,
        config: AppModelEnrichmentConfig,
        *,
        transport: ChatTransport | None = None,
        inference: AppModelInferenceService | None = None,
    ) -> None:
        self.config = config
        self.transport = transport or OllamaChatClient(config.base_url, config.timeout_seconds).chat
        self.inference = inference or AppModelInferenceService()

    def enrich(
        self,
        *,
        app_model: AppModel,
        target: TargetConfig,
        states: list[object],
        observations: list[RawObservation],
    ) -> AppModel:
        if not self.config.enabled or self.config.provider is not EnrichmentProvider.OLLAMA or not self.config.model:
            return app_model

        observations_by_id = {item.observation_id: item for item in observations}
        updated_screens: list[ScreenModel] = []
        enriched_count = 0
        for screen in app_model.screens:
            if screen.confidence >= self.config.min_confidence_for_skip or enriched_count >= self.config.max_screens:
                updated_screens.append(screen)
                continue
            observation = observations_by_id.get(screen.state_id.replace(":state:", ":observation:"))
            enriched = self._enrich_screen(screen=screen, target=target, observation=observation)
            if enriched is not None:
                enriched_count += 1
            updated_screens.append(enriched or screen)

        sections = self.inference.build_sections(updated_screens)
        gates = self.inference.build_gates(updated_screens)
        return app_model.model_copy(update={"screens": updated_screens, "sections": sections, "gates": gates})

    def _enrich_screen(
        self,
        *,
        screen: ScreenModel,
        target: TargetConfig,
        observation: RawObservation | None,
    ) -> ScreenModel | None:
        payload = {
            "model": self.config.model,
            "stream": False,
            "format": ScreenEnrichmentPayload.model_json_schema(),
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                self._user_message(screen=screen, target=target, observation=observation),
            ],
        }
        if self.config.keep_alive is not None:
            payload["keep_alive"] = self.config.keep_alive
        try:
            response = self.transport(payload)
            content = self._extract_content(response)
            if content is None:
                return None
            parsed = ScreenEnrichmentPayload.model_validate_json(content)
        except (OSError, ValidationError, json.JSONDecodeError, ValueError):
            return None

        update: dict[str, object] = {
            "label": parsed.label,
            "archetype": parsed.archetype,
            "section_id": self._normalize_section_id(parsed.section_id or screen.section_id),
            "confidence": max(screen.confidence, parsed.confidence),
            "inferred_from": [*screen.inferred_from, f"external:{self.config.model}"],
        }
        return screen.model_copy(update=update)

    def _system_prompt(self) -> str:
        if self.config.system_prompt:
            return self.config.system_prompt
        return (
            "You classify application screens for UI exploration. "
            "Return only JSON matching the provided schema. "
            "Use concise human-readable labels. "
            "Prefer archetypes grounded in the visible UI. "
            "Do not invent actions or hidden state."
        )

    def _user_message(
        self,
        *,
        screen: ScreenModel,
        target: TargetConfig,
        observation: RawObservation | None,
    ) -> dict[str, object]:
        content = {
            "target_app_id": target.app_id,
            "platform": target.platform.value,
            "current_label": screen.label,
            "current_archetype": screen.archetype.value,
            "current_section": screen.section_id,
            "current_confidence": screen.confidence,
            "observation_url": None if observation is None else observation.url,
            "observation_title": None if observation is None else observation.title,
        }
        message: dict[str, object] = {"role": "user", "content": json.dumps(content, sort_keys=True)}
        if observation and self.config.enrich_with_images and observation.screenshot_path:
            image_bytes = Path(observation.screenshot_path).read_bytes()
            message["images"] = [base64.b64encode(image_bytes).decode("ascii")]
        return message

    def _extract_content(self, response: dict[str, object]) -> str | None:
        message = response.get("message")
        if not isinstance(message, dict):
            return None
        content = message.get("content")
        return content if isinstance(content, str) else None

    def _normalize_section_id(self, value: str | None) -> str | None:
        if value is None:
            return None
        compact = value.strip().lower().replace(" ", "_").replace("-", "_")
        return compact or None

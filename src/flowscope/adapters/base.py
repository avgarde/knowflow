"""Platform adapter interfaces."""

from __future__ import annotations

from typing import Protocol

from flowscope.schemas.core import ConcreteAction, Element, RawObservation, TargetConfig


class PlatformAdapter(Protocol):
    """Protocol for platform-specific automation adapters."""

    def launch(self, target: TargetConfig) -> None:
        """Launch the target application and initialize the automation session."""

    def goto(self, destination: str) -> None:
        """Navigate to a platform-specific destination."""

    def capture_observation(self, observation_id: str) -> RawObservation:
        """Capture a raw observation from the current target state."""

    def list_interactable_handles(self) -> list[Element]:
        """List interactable elements visible in the current target state."""

    def execute(self, action: ConcreteAction) -> bool:
        """Execute a concrete action and return whether it completed successfully."""

    def recover(self) -> bool:
        """Attempt a bounded recovery strategy after an execution failure."""

    def close(self) -> None:
        """Close the automation session and release resources."""

"""Common perception interfaces."""

from __future__ import annotations

from typing import Protocol

from flowscope.schemas.core import PerceivedState, RawObservation


class PerceptionFrontend(Protocol):
    """Protocol for platform-specific perception frontends."""

    def perceive(self, observation: RawObservation) -> PerceivedState:
        """Transform a raw observation into a normalized perceived state."""

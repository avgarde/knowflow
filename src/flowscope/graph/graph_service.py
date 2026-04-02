"""State-transition graph construction and traversal."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from flowscope.schemas.core import TraceStep, Transition
from flowscope.storage import ObservationRepository, StateRepository, TraceStepRepository, TransitionRepository


@dataclass(frozen=True)
class ReplayReference:
    """Replay references tying states to observations and trace steps."""

    state_id: str
    observation_id: str
    trace_step_id: str
    action_id: str | None
    transition_id: str | None


class GraphService:
    """Builds and queries an in-memory state-transition graph from persisted records."""

    def __init__(
        self,
        *,
        state_repository: StateRepository,
        transition_repository: TransitionRepository,
        trace_step_repository: TraceStepRepository,
        observation_repository: ObservationRepository,
    ) -> None:
        self.states = state_repository
        self.transitions = transition_repository
        self.trace_steps = trace_step_repository
        self.observations = observation_repository

    def adjacency(self) -> dict[str, list[str]]:
        """Build a directed adjacency map from persisted transitions."""

        adjacency: dict[str, list[str]] = {}
        for transition in self.transitions.list():
            adjacency.setdefault(transition.from_state_id, []).append(transition.to_state_id)
            adjacency.setdefault(transition.to_state_id, [])
        return adjacency

    def reconstruct_path(self, start_state_id: str, end_state_id: str) -> list[str]:
        """Reconstruct the shortest path of states using BFS."""

        if start_state_id == end_state_id:
            return [start_state_id]

        adjacency = self.adjacency()
        queue: deque[str] = deque([start_state_id])
        parents: dict[str, str | None] = {start_state_id: None}

        while queue:
            current = queue.popleft()
            for neighbor in adjacency.get(current, []):
                if neighbor in parents:
                    continue
                parents[neighbor] = current
                if neighbor == end_state_id:
                    return self._build_path(parents, end_state_id)
                queue.append(neighbor)
        return []

    def transitions_for_state(self, state_id: str) -> list[Transition]:
        """List outbound transitions from a state."""

        return [transition for transition in self.transitions.list() if transition.from_state_id == state_id]

    def replay_references_for_state(self, state_id: str) -> list[ReplayReference]:
        """Return trace-linked replay references for a state."""

        references: list[ReplayReference] = []
        for step in self.trace_steps.list():
            if step.state_id != state_id:
                continue
            if self.observations.get(step.observation_id) is None:
                continue
            references.append(
                ReplayReference(
                    state_id=state_id,
                    observation_id=step.observation_id,
                    trace_step_id=step.step_id,
                    action_id=step.action_id,
                    transition_id=step.transition_id,
                )
            )
        return references

    def _build_path(self, parents: dict[str, str | None], end_state_id: str) -> list[str]:
        path: list[str] = [end_state_id]
        current = end_state_id
        while parents[current] is not None:
            current = parents[current] or current
            path.append(current)
        path.reverse()
        return path

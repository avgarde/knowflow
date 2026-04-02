"""Trace querying and replay reference helpers."""

from __future__ import annotations

from dataclasses import dataclass

from flowscope.schemas.core import Trace, TraceStep
from flowscope.storage import ObservationRepository, TraceRepository, TraceStepRepository


@dataclass(frozen=True)
class TraceReplayStep:
    """Replay-enriched trace step."""

    step_id: str
    index: int
    state_id: str
    observation_id: str
    action_id: str | None
    transition_id: str | None
    screenshot_path: str | None


class TraceService:
    """Provides ordered trace access and replay references."""

    def __init__(
        self,
        *,
        trace_repository: TraceRepository,
        trace_step_repository: TraceStepRepository,
        observation_repository: ObservationRepository,
    ) -> None:
        self.traces = trace_repository
        self.trace_steps = trace_step_repository
        self.observations = observation_repository

    def ordered_steps(self, trace_id: str) -> list[TraceStep]:
        """Return trace steps ordered by index."""

        trace = self.traces.get(trace_id)
        if trace is None:
            return []
        steps = [
            step
            for step in self.trace_steps.list()
            if step.trace_id == trace.trace_id or step.step_id in set(trace.step_ids)
        ]
        return sorted(steps, key=lambda step: step.index)

    def replay_steps(self, trace_id: str) -> list[TraceReplayStep]:
        """Return trace steps enriched with observation replay references."""

        replay_steps: list[TraceReplayStep] = []
        for step in self.ordered_steps(trace_id):
            observation = self.observations.get(step.observation_id)
            replay_steps.append(
                TraceReplayStep(
                    step_id=step.step_id,
                    index=step.index,
                    state_id=step.state_id,
                    observation_id=step.observation_id,
                    action_id=step.action_id,
                    transition_id=step.transition_id,
                    screenshot_path=None if observation is None else observation.screenshot_path,
                )
            )
        return replay_steps

    def has_complete_replay(self, trace_id: str) -> bool:
        """Return whether all trace steps reference persisted observations."""

        steps = self.ordered_steps(trace_id)
        if not steps:
            return False
        return all(self.observations.get(step.observation_id) is not None for step in steps)

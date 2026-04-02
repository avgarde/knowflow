"""Deterministic flow segmentation helpers."""

from __future__ import annotations

from dataclasses import dataclass

from flowscope.schemas.core import TraceStep


@dataclass(frozen=True)
class FlowSegment:
    """Candidate contiguous trace segment."""

    segment_id: str
    step_ids: list[str]
    state_ids: list[str]
    transition_ids: list[str]
    evidence_refs: list[str]
    start_state_id: str
    end_state_id: str


def collapse_oscillation(steps: list[TraceStep]) -> list[TraceStep]:
    """Collapse trivial A-B-A oscillations conservatively."""

    if len(steps) < 3:
        return steps

    collapsed: list[TraceStep] = []
    index = 0
    while index < len(steps):
        if (
            index + 2 < len(steps)
            and steps[index].state_id == steps[index + 2].state_id
            and steps[index].state_id != steps[index + 1].state_id
        ):
            collapsed.append(steps[index])
            index += 3
            continue
        collapsed.append(steps[index])
        index += 1
    return collapsed


def segment_trace(trace_id: str, steps: list[TraceStep]) -> list[FlowSegment]:
    """Segment a trace into deterministic candidate flows."""

    if not steps:
        return []

    segments: list[FlowSegment] = []
    current: list[TraceStep] = [steps[0]]
    segment_index = 0

    for step in steps[1:]:
        previous = current[-1]
        boundary = step.transition_id is None or step.action_id is None or step.state_id == previous.state_id
        if boundary and len(current) > 1:
            segments.append(_build_segment(trace_id, segment_index, current))
            segment_index += 1
            current = [step]
        else:
            current.append(step)

    if current:
        segments.append(_build_segment(trace_id, segment_index, current))
    return [segment for segment in segments if len(segment.step_ids) > 1]


def variant_key(segment: FlowSegment) -> str:
    """Derive a grouping key for similar flows."""

    return f"{segment.start_state_id}->{segment.end_state_id}:{len(segment.step_ids)}"


def _build_segment(trace_id: str, segment_index: int, steps: list[TraceStep]) -> FlowSegment:
    return FlowSegment(
        segment_id=f"{trace_id}:segment:{segment_index}",
        step_ids=[step.step_id for step in steps],
        state_ids=[step.state_id for step in steps],
        transition_ids=[step.transition_id for step in steps if step.transition_id is not None],
        evidence_refs=[step.observation_id for step in steps],
        start_state_id=steps[0].state_id,
        end_state_id=steps[-1].state_id,
    )

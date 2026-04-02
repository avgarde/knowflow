"""In-process exploration orchestration."""

from __future__ import annotations

from dataclasses import dataclass

from flowscope.adapters.base import PlatformAdapter
from flowscope.canonicalization import Canonicalizer
from flowscope.exploration import DeterministicExplorer, ExplorationFrontier
from flowscope.operator import OperatorAgent
from flowscope.orchestrator.runtime_events import RuntimeEvent
from flowscope.perception.common.interfaces import PerceptionFrontend
from flowscope.safety import SafetyGovernor
from flowscope.schemas.core import TargetConfig, Trace, TraceStep, Transition
from flowscope.storage import (
    AppendOnlyEventLog,
    ObservationRepository,
    StateRepository,
    TraceRepository,
    TransitionRepository,
)
from flowscope.storage.base import Repository


@dataclass(frozen=True)
class RunSummary:
    """Summary of a completed orchestration run."""

    run_id: str
    trace_id: str
    discovered_states: int
    executed_actions: int
    frontier_exhausted: bool


class RunOrchestrator:
    """Coordinates adapter, perception, canonicalization, and frontier-driven exploration."""

    def __init__(
        self,
        *,
        adapter: PlatformAdapter,
        perception: PerceptionFrontend,
        canonicalizer: Canonicalizer,
        observation_repository: ObservationRepository,
        state_repository: StateRepository,
        transition_repository: TransitionRepository,
        trace_repository: TraceRepository,
        trace_step_repository: Repository[TraceStep],
        event_log: AppendOnlyEventLog,
        explorer: DeterministicExplorer | None = None,
        operator: OperatorAgent | None = None,
        safety_governor: SafetyGovernor | None = None,
    ) -> None:
        self.adapter = adapter
        self.perception = perception
        self.canonicalizer = canonicalizer
        self.observations = observation_repository
        self.states = state_repository
        self.transitions = transition_repository
        self.traces = trace_repository
        self.trace_steps = trace_step_repository
        self.event_log = event_log
        self.explorer = explorer or DeterministicExplorer()
        self.operator = operator or OperatorAgent()
        self.safety_governor = safety_governor or SafetyGovernor()
        self.frontier = ExplorationFrontier()

    def run(self, target: TargetConfig, *, run_id: str) -> RunSummary:
        """Execute a bounded exploration run."""

        action_count = 0
        discovered_fingerprints: dict[str, str] = {}
        trace = Trace(trace_id=f"{run_id}:trace", target_app_id=target.app_id)
        self.traces.put(trace)

        self.adapter.launch(target)
        try:
            current_state_id = self._capture_state(run_id=run_id, state_index=0, trace=trace, action_count=0)
            initial_state = self.states.get(current_state_id)
            if initial_state is None:
                raise RuntimeError("Initial canonical state was not persisted")
            discovered_fingerprints[initial_state.fingerprint] = initial_state.state_id
            self._enqueue_objectives(initial_state.state_id, 0)

            while action_count < target.max_actions:
                objective = self.frontier.pop()
                if objective is None:
                    break
                if objective.depth >= target.max_depth:
                    self._emit_event(
                        run_id=run_id,
                        event_type="objective.skipped.max_depth",
                        action_count=action_count,
                        state_id=objective.state_id,
                        payload={"objective_id": objective.objective_id},
                    )
                    continue

                action_count += 1
                proposal = self.operator.propose(
                    objective,
                    action_id=f"{run_id}:action:{action_count}",
                    proposal_id=f"{run_id}:proposal:{action_count}",
                )
                decision = self.safety_governor.evaluate(
                    proposal,
                    decision_id=f"{run_id}:safety:{action_count}",
                )
                self._emit_event(
                    run_id=run_id,
                    event_type="safety.allowed" if decision.decision.value == "allow" else "safety.denied",
                    action_count=action_count,
                    state_id=objective.state_id,
                    payload={"proposal_id": proposal.proposal_id, "decision_id": decision.decision_id},
                )
                if decision.decision.value != "allow":
                    continue

                self.explorer.mark_executed(objective)
                success = self.adapter.execute(proposal.action)
                self._emit_event(
                    run_id=run_id,
                    event_type="action.executed" if success else "action.failed",
                    action_count=action_count,
                    state_id=objective.state_id,
                    payload={"action_id": proposal.action.action_id, "objective_id": objective.objective_id},
                )
                if not success:
                    recovered = self.adapter.recover()
                    self._emit_event(
                        run_id=run_id,
                        event_type="recovery.succeeded" if recovered else "recovery.failed",
                        action_count=action_count,
                        state_id=objective.state_id,
                        payload={"proposal_id": proposal.proposal_id},
                    )
                    continue

                next_state_id = self._capture_state(
                    run_id=run_id,
                    state_index=action_count,
                    trace=trace,
                    action_count=action_count,
                    action_id=proposal.action.action_id,
                    action_summary=self._summarize_action(proposal),
                    from_state_id=objective.state_id,
                )
                next_state = self.states.get(next_state_id)
                if next_state is None:
                    raise RuntimeError("Next canonical state was not persisted")
                is_new = next_state.fingerprint not in discovered_fingerprints
                discovered_fingerprints.setdefault(next_state.fingerprint, next_state.state_id)
                self._enqueue_objectives(next_state.state_id, objective.depth + 1)

            self.traces.put(trace)
            self._emit_event(
                run_id=run_id,
                event_type="run.completed",
                action_count=action_count,
                payload={"trace_id": trace.trace_id, "states": str(len(discovered_fingerprints))},
            )
            return RunSummary(
                run_id=run_id,
                trace_id=trace.trace_id,
                discovered_states=len(discovered_fingerprints),
                executed_actions=action_count,
                frontier_exhausted=len(self.frontier) == 0,
            )
        finally:
            self.adapter.close()

    def _capture_state(
        self,
        *,
        run_id: str,
        state_index: int,
        trace: Trace,
        action_count: int,
        action_id: str | None = None,
        action_summary: str | None = None,
        from_state_id: str | None = None,
    ) -> str:
        observation_id = f"{run_id}:observation:{state_index}"
        observation = self.adapter.capture_observation(observation_id)
        self.observations.put(observation)
        perceived = self.perception.perceive(observation)
        canonical = self.canonicalizer.canonicalize(perceived, state_id=f"{run_id}:state:{state_index}")
        self.states.put(canonical)

        transition_id: str | None = None
        if from_state_id is not None and action_id is not None:
            transition_id = f"{run_id}:transition:{state_index}"
            self.transitions.put(
                Transition(
                    transition_id=transition_id,
                    from_state_id=from_state_id,
                    to_state_id=canonical.state_id,
                    action_id=action_id,
                    action_summary=action_summary,
                    success=True,
                )
            )

        trace.step_ids.append(f"{run_id}:step:{state_index}")
        self.trace_steps.put(
            TraceStep(
                step_id=f"{run_id}:step:{state_index}",
                trace_id=trace.trace_id,
                index=state_index,
                state_id=canonical.state_id,
                observation_id=observation.observation_id,
                action_id=action_id,
                transition_id=transition_id,
            )
        )
        self._emit_event(
            run_id=run_id,
            event_type="state.captured",
            action_count=action_count,
            state_id=canonical.state_id,
            payload={"observation_id": observation.observation_id, "fingerprint": canonical.fingerprint},
        )
        return canonical.state_id

    def _enqueue_objectives(self, state_id: str, depth: int) -> None:
        state = self.states.get(state_id)
        if state is None:
            raise RuntimeError(f"Missing state {state_id} while enqueuing objectives")
        objectives = self.explorer.derive_objectives(
            state,
            self.adapter.list_interactable_handles(),
            depth=depth,
        )
        for objective in objectives:
            self.frontier.push(objective)

    def _emit_event(
        self,
        *,
        run_id: str,
        event_type: str,
        action_count: int,
        state_id: str | None = None,
        payload: dict[str, str] | None = None,
    ) -> None:
        event = RuntimeEvent(
            event_id=f"{run_id}:{event_type}:{action_count}:{state_id or 'none'}",
            run_id=run_id,
            event_type=event_type,
            action_count=action_count,
            state_id=state_id,
            payload=payload or {},
        )
        self.event_log.append(event_type, event)

    def _summarize_action(self, proposal) -> str | None:  # type: ignore[no-untyped-def]
        rationale = (proposal.rationale or "").strip()
        if rationale:
            return rationale
        target = proposal.action.target_element_id or "target"
        return f"{proposal.action.action_type.value} {target}"

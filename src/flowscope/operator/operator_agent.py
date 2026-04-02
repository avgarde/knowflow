"""Deterministic operator that maps objectives to action proposals."""

from __future__ import annotations

from flowscope.exploration.objectives import ExplorationObjective
from flowscope.schemas.core import ActionProposal, ConcreteAction


class OperatorAgent:
    """Converts exploration objectives into executable action proposals."""

    def propose(self, objective: ExplorationObjective, *, action_id: str, proposal_id: str) -> ActionProposal:
        """Create a deterministic action proposal from an objective."""

        action = ConcreteAction(
            action_id=action_id,
            action_type=objective.action_type,
            target_element_id=objective.target_element_id,
            value=objective.value,
        )
        return ActionProposal(
            proposal_id=proposal_id,
            state_id=objective.state_id,
            action=action,
            rationale=objective.rationale,
            objective=objective.objective_type,
            confidence=max(0.1, min(1.0, objective.novelty_score)),
        )

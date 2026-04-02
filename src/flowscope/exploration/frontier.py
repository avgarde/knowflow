"""Priority frontier for BFS plus novelty exploration."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field

from flowscope.exploration.objectives import ExplorationObjective


@dataclass(order=True)
class FrontierItem:
    """Comparable frontier item for priority queue ordering."""

    priority: tuple[int, float, int]
    objective: ExplorationObjective = field(compare=False)


class ExplorationFrontier:
    """Priority queue balancing shallow exploration with novelty."""

    def __init__(self) -> None:
        self._heap: list[FrontierItem] = []
        self._seen_ids: set[str] = set()
        self._sequence = 0

    def push(self, objective: ExplorationObjective) -> bool:
        """Add an objective if it has not already been enqueued."""

        if objective.objective_id in self._seen_ids:
            return False
        self._seen_ids.add(objective.objective_id)
        self._sequence += 1
        priority = (objective.depth, -objective.model_score, -objective.novelty_score, self._sequence)
        heapq.heappush(self._heap, FrontierItem(priority=priority, objective=objective))
        return True

    def pop(self) -> ExplorationObjective | None:
        """Pop the next exploration objective, if any."""

        if not self._heap:
            return None
        return heapq.heappop(self._heap).objective

    def __len__(self) -> int:
        return len(self._heap)

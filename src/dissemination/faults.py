"""Seeded crash-stop scenarios, separate from dissemination decisions."""

import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FaultScenario:
    source_id: int
    failed_ids: tuple[int, ...]


class FaultInjector:
    @staticmethod
    def initial_scenario(
        node_count: int, failed_fraction: float, source_rng: random.Random, fault_rng: random.Random
    ) -> FaultScenario:
        if not 0 <= failed_fraction <= 1:
            raise ValueError("failed_fraction must be in [0, 1]")
        source_id = source_rng.randrange(node_count)
        candidates = [node_id for node_id in range(node_count) if node_id != source_id]
        fault_rng.shuffle(candidates)
        failed_count = round(failed_fraction * len(candidates))
        return FaultScenario(source_id, tuple(sorted(candidates[:failed_count])))

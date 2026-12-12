"""Post-run coverage and threshold metrics from actual delivery timestamps."""

import math
from dataclasses import dataclass, field

from dissemination.model import Message, MessageKind

THRESHOLDS = (0.5, 0.9, 0.99, 1.0)


@dataclass(slots=True)
class MetricsCollector:
    source_id: int
    received_at: dict[int, float] = field(default_factory=dict)

    def on_delivery(self, node_id: int, message: Message, at_ms: float, is_new: bool) -> None:
        if message.kind is MessageKind.DATA and is_new and node_id != self.source_id:
            self.received_at[node_id] = at_ms

    def coverage(self, targets: tuple[int, ...]) -> float:
        if not targets:
            return 1.0
        return sum(node_id in self.received_at for node_id in targets) / len(targets)

    def threshold_times(self, targets: tuple[int, ...]) -> dict[str, float | None]:
        arrivals = sorted(
            self.received_at[node_id] for node_id in targets if node_id in self.received_at
        )
        if not targets:
            return {"t50": 0.0, "t90": 0.0, "t99": 0.0, "t100": 0.0}
        return {
            f"t{int(threshold * 100)}": arrivals[needed - 1] if len(arrivals) >= needed else None
            for threshold in THRESHOLDS
            for needed in [math.ceil(threshold * len(targets))]
        }

    def series(
        self, targets: tuple[int, ...], duration_ms: float, sample_ms: float
    ) -> list[tuple[float, float]]:
        if sample_ms <= 0:
            raise ValueError("sample_ms must be positive")
        arrivals = sorted(
            self.received_at[node_id] for node_id in targets if node_id in self.received_at
        )
        points = [index * sample_ms for index in range(math.floor(duration_ms / sample_ms) + 1)]
        if not points or points[-1] != duration_ms:
            points.append(duration_ms)
        count = 0
        values = []
        for at_ms in points:
            while count < len(arrivals) and arrivals[count] <= at_ms:
                count += 1
            values.append((at_ms, count / len(targets) if targets else 1.0))
        return values

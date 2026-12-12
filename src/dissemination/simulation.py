"""Deterministic, independently replayable one-message simulations."""

import hashlib
import random
import time
from dataclasses import asdict, dataclass, field

import simpy

from dissemination.faults import FaultInjector
from dissemination.metrics import MetricsCollector
from dissemination.model import Message, Node
from dissemination.network import Network, NetworkConfig
from dissemination.protocols import (
    Broadcast,
    GossipPull,
    GossipPush,
    GossipPushPull,
    Multicast,
    Unicast,
)
from dissemination.protocols.base import DisseminationProtocol

ALGORITHMS = (
    "unicast",
    "multicast",
    "broadcast",
    "gossip_push",
    "gossip_pull",
    "gossip_push_pull",
)


def derive_seed(seed: int, stream: str) -> int:
    digest = hashlib.blake2b(f"{seed}:{stream}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big")


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    algorithm: str = "gossip_push"
    node_count: int = 256
    duration_ms: float = 10_000
    seed: int = 1
    payload_bytes: int = 1024
    failed_fraction: float = 0.0
    multicast_group_size: int = 32
    fanout: int = 3
    interval_ms: float = 100.0
    network: NetworkConfig = field(default_factory=NetworkConfig)

    def __post_init__(self) -> None:
        if self.algorithm not in ALGORITHMS:
            raise ValueError(f"unknown algorithm: {self.algorithm}")
        if self.node_count < 2 or self.duration_ms <= 0 or self.payload_bytes < 0:
            raise ValueError("invalid cluster size, duration, or payload size")
        if not 0 <= self.failed_fraction <= 1:
            raise ValueError("failed_fraction must be in [0, 1]")


def make_protocol(config: SimulationConfig) -> DisseminationProtocol:
    match config.algorithm:
        case "unicast":
            return Unicast()
        case "multicast":
            return Multicast(config.multicast_group_size)
        case "broadcast":
            return Broadcast()
        case "gossip_push":
            return GossipPush(config.fanout, config.interval_ms)
        case "gossip_pull":
            return GossipPull(config.fanout, config.interval_ms)
        case "gossip_push_pull":
            return GossipPushPull(config.fanout, config.interval_ms)
        case _:
            raise AssertionError("validated algorithm is missing")


@dataclass(slots=True)
class RunResult:
    config: SimulationConfig
    source_id: int
    failed_ids: tuple[int, ...]
    target_count: int
    survivor_count: int
    received_at: dict[int, float]
    all_times: dict[str, float | None]
    survivor_times: dict[str, float | None]
    coverage_all: float
    coverage_survivor: float
    logical_sends: int
    recipient_copies: int
    delivered_copies: int
    lost_copies: int
    failed_recipient_copies: int
    duplicate_data_copies: int
    bytes_sent: int
    recipient_bytes: int
    sends_by_node: dict[int, int]
    wall_seconds: float

    def row(self) -> dict[str, object]:
        return {
            **{key: value for key, value in asdict(self.config).items() if key != "network"},
            **{f"network_{key}": value for key, value in asdict(self.config.network).items()},
            "source_id": self.source_id,
            "failed_ids": ",".join(map(str, self.failed_ids)),
            "target_count": self.target_count,
            "survivor_count": self.survivor_count,
            **{f"all_{key}": value for key, value in self.all_times.items()},
            **{f"survivor_{key}": value for key, value in self.survivor_times.items()},
            "coverage_all": self.coverage_all,
            "coverage_survivor": self.coverage_survivor,
            "logical_sends": self.logical_sends,
            "recipient_copies": self.recipient_copies,
            "delivered_copies": self.delivered_copies,
            "lost_copies": self.lost_copies,
            "failed_recipient_copies": self.failed_recipient_copies,
            "duplicate_data_copies": self.duplicate_data_copies,
            "bytes_sent": self.bytes_sent,
            "recipient_bytes": self.recipient_bytes,
            "copies_per_unique": (
                self.recipient_copies / len(self.received_at) if self.received_at else None
            ),
            "wall_seconds": self.wall_seconds,
        }


class Simulation:
    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self.collector: MetricsCollector | None = None

    def run(self) -> RunResult:
        started = time.perf_counter()
        config = self.config
        env = simpy.Environment()
        all_ids = tuple(range(config.node_count))
        nodes = {
            node_id: Node(node_id, tuple(peer for peer in all_ids if peer != node_id))
            for node_id in all_ids
        }
        scenario = FaultInjector.initial_scenario(
            config.node_count,
            config.failed_fraction,
            random.Random(derive_seed(config.seed, "source")),
            random.Random(derive_seed(config.seed, "faults")),
        )
        for failed_id in scenario.failed_ids:
            nodes[failed_id].crash()
        collector = MetricsCollector(scenario.source_id)
        self.collector = collector
        network = Network(
            env,
            nodes,
            config.network,
            random.Random(derive_seed(config.seed, "loss")),
            random.Random(derive_seed(config.seed, "delay")),
            collector.on_delivery,
        )
        message = Message("update-1", scenario.source_id, bytes(config.payload_bytes))
        source = nodes[scenario.source_id]
        source.receive(message, scenario.source_id)
        protocol = make_protocol(config)
        for node_id in all_ids:
            protocol.attach(
                nodes[node_id],
                env,
                network,
                message.message_id,
                random.Random(derive_seed(config.seed, f"gossip:{node_id}")),
            )
        protocol.start(source, network, message)
        env.run(until=config.duration_ms)
        targets = tuple(node_id for node_id in all_ids if node_id != scenario.source_id)
        survivors = tuple(node_id for node_id in targets if nodes[node_id].alive)
        stats = network.stats
        return RunResult(
            config=config,
            source_id=scenario.source_id,
            failed_ids=scenario.failed_ids,
            target_count=len(targets),
            survivor_count=len(survivors),
            received_at=dict(collector.received_at),
            all_times=collector.threshold_times(targets),
            survivor_times=collector.threshold_times(survivors),
            coverage_all=collector.coverage(targets),
            coverage_survivor=collector.coverage(survivors),
            logical_sends=stats.logical_sends,
            recipient_copies=stats.recipient_copies,
            delivered_copies=stats.delivered_copies,
            lost_copies=stats.lost_copies,
            failed_recipient_copies=stats.failed_recipient_copies,
            duplicate_data_copies=stats.duplicate_data_copies,
            bytes_sent=stats.bytes_sent,
            recipient_bytes=stats.recipient_bytes,
            sends_by_node=dict(stats.sends_by_node),
            wall_seconds=time.perf_counter() - started,
        )

"""Shared network with sender serialization and independent recipient-copy loss."""

import random
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import simpy

from dissemination.model import Message, MessageKind, Node

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator


@dataclass(frozen=True, slots=True)
class NetworkConfig:
    loss_probability: float = 0.0
    min_latency_ms: float = 5.0
    max_latency_ms: float = 20.0
    bandwidth_mbps: float = 10.0

    def __post_init__(self) -> None:
        if not 0 <= self.loss_probability <= 1:
            raise ValueError("loss_probability must be in [0, 1]")
        if self.min_latency_ms < 0 or self.max_latency_ms < self.min_latency_ms:
            raise ValueError("invalid latency range")
        if self.bandwidth_mbps <= 0:
            raise ValueError("bandwidth_mbps must be positive")


@dataclass(slots=True)
class NetworkStats:
    logical_sends: int = 0
    recipient_copies: int = 0
    delivered_copies: int = 0
    lost_copies: int = 0
    failed_recipient_copies: int = 0
    duplicate_data_copies: int = 0
    bytes_sent: int = 0
    recipient_bytes: int = 0
    sends_by_node: dict[int, int] = field(default_factory=lambda: defaultdict(int))


@dataclass(frozen=True, slots=True)
class Transmission:
    sender_id: int
    recipients: tuple[int, ...]
    message: Message


class Network:
    def __init__(
        self,
        env: simpy.Environment,
        nodes: dict[int, Node],
        config: NetworkConfig,
        loss_rng: random.Random,
        delay_rng: random.Random,
        on_delivery: "Callable[[int, Message, float, bool], None] | None" = None,
    ) -> None:
        self.env = env
        self.nodes = nodes
        self.config = config
        self.loss_rng = loss_rng
        self.delay_rng = delay_rng
        self.on_delivery = on_delivery
        self.stats = NetworkStats()
        self.queues: dict[int, simpy.Store] = {
            node_id: simpy.Store(env) for node_id in sorted(nodes)
        }
        for node_id in sorted(nodes):
            env.process(self._sender(node_id))

    def send(self, sender_id: int, recipients: "Iterable[int]", message: Message) -> bool:
        if sender_id not in self.nodes or not self.nodes[sender_id].alive:
            return False
        target_ids = tuple(recipients)
        if len(target_ids) != len(set(target_ids)):
            raise ValueError("duplicate recipients in one logical send")
        if sender_id in target_ids:
            raise ValueError("self-send is forbidden")
        if any(node_id not in self.nodes for node_id in target_ids):
            raise ValueError("unknown recipient")
        if not target_ids:
            return False
        self.queues[sender_id].put(Transmission(sender_id, target_ids, message))
        return True

    def _sender(self, node_id: int) -> "Iterator[simpy.Event]":
        queue = self.queues[node_id]
        while True:
            transmission: Transmission = yield queue.get()
            if not self.nodes[node_id].alive:
                continue
            duration_ms = (
                transmission.message.size_bytes
                * 8
                / (self.config.bandwidth_mbps * 1_000_000)
                * 1000
            )
            yield self.env.timeout(duration_ms)
            if not self.nodes[node_id].alive:
                continue
            self.stats.logical_sends += 1
            self.stats.bytes_sent += transmission.message.size_bytes
            self.stats.sends_by_node[node_id] += 1
            for recipient_id in transmission.recipients:
                self.stats.recipient_copies += 1
                self.stats.recipient_bytes += transmission.message.size_bytes
                delay = self.delay_rng.uniform(
                    self.config.min_latency_ms, self.config.max_latency_ms
                )
                lost = self.loss_rng.random() < self.config.loss_probability
                self.env.process(self._deliver(transmission, recipient_id, delay, lost))

    def _deliver(
        self, transmission: Transmission, recipient_id: int, delay_ms: float, lost: bool
    ) -> "Iterator[simpy.Event]":
        yield self.env.timeout(delay_ms)
        if lost:
            self.stats.lost_copies += 1
            return
        node = self.nodes[recipient_id]
        if not node.alive:
            self.stats.failed_recipient_copies += 1
            return
        is_new = node.receive(transmission.message, transmission.sender_id)
        self.stats.delivered_copies += 1
        if transmission.message.kind is MessageKind.DATA and not is_new:
            self.stats.duplicate_data_copies += 1
        if self.on_delivery is not None:
            self.on_delivery(recipient_id, transmission.message, self.env.now, is_new)

"""Asynchronous periodic push, pull, and push-pull for a single update."""

import random
from dataclasses import dataclass
from typing import ClassVar

import simpy

from dissemination.model import Message, MessageKind, Node
from dissemination.network import Network


@dataclass(frozen=True, slots=True)
class _Gossip:
    fanout: int = 3
    interval_ms: float = 100.0
    name: ClassVar[str] = "gossip"

    def __post_init__(self) -> None:
        if self.fanout < 1 or self.interval_ms <= 0:
            raise ValueError("fanout and interval_ms must be positive")

    def attach(
        self,
        node: Node,
        env: simpy.Environment,
        network: Network,
        message_id: str,
        rng: random.Random,
    ) -> None:
        node.on_message = lambda own, message, sender: self._on_message(
            own, message, sender, network
        )
        env.process(self._run(node, env, network, message_id, rng))

    def start(self, source: Node, network: Network, message: Message) -> None:
        # The source already owns the update; periodic local processes do the dissemination.
        pass

    def _targets(self, node: Node, rng: random.Random) -> tuple[int, ...]:
        count = min(self.fanout, len(node.peers))
        return tuple(rng.sample(node.peers, count))

    def _run(
        self,
        node: Node,
        env: simpy.Environment,
        network: Network,
        message_id: str,
        rng: random.Random,
    ):
        yield env.timeout(rng.uniform(0, self.interval_ms))
        while node.alive:
            self._tick(node, network, message_id, rng)
            yield env.timeout(self.interval_ms)

    def _tick(self, node: Node, network: Network, message_id: str, rng: random.Random) -> None:
        raise NotImplementedError

    def _on_message(self, node: Node, message: Message, sender_id: int, network: Network) -> None:
        pass


class GossipPush(_Gossip):
    name = "gossip_push"

    def _tick(self, node: Node, network: Network, message_id: str, rng: random.Random) -> None:
        message = node.known_messages.get(message_id)
        if message is not None:
            for recipient_id in self._targets(node, rng):
                network.send(node.node_id, (recipient_id,), message)


class GossipPull(_Gossip):
    name = "gossip_pull"

    def _tick(self, node: Node, network: Network, message_id: str, rng: random.Random) -> None:
        if message_id not in node.known_messages:
            request = Message(message_id, node.node_id, kind=MessageKind.REQUEST)
            for recipient_id in self._targets(node, rng):
                network.send(node.node_id, (recipient_id,), request)

    def _on_message(self, node: Node, message: Message, sender_id: int, network: Network) -> None:
        if message.kind is MessageKind.REQUEST:
            known = node.known_messages.get(message.message_id)
            if known is not None:
                network.send(node.node_id, (sender_id,), known)


class GossipPushPull(GossipPull):
    name = "gossip_push_pull"

    def _tick(self, node: Node, network: Network, message_id: str, rng: random.Random) -> None:
        known = node.known_messages.get(message_id)
        outbound = known or Message(message_id, node.node_id, kind=MessageKind.REQUEST)
        for recipient_id in self._targets(node, rng):
            network.send(node.node_id, (recipient_id,), outbound)

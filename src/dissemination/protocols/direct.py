"""One-shot source-driven strategies with distinct logical send counts."""

import random
from dataclasses import dataclass

import simpy

from dissemination.model import Message, Node
from dissemination.network import Network


class _Direct:
    name = "direct"

    def attach(
        self,
        node: Node,
        env: simpy.Environment,
        network: Network,
        message_id: str,
        rng: random.Random,
    ) -> None:
        pass


class Unicast(_Direct):
    name = "unicast"

    def start(self, source: Node, network: Network, message: Message) -> None:
        for recipient_id in source.peers:
            network.send(source.node_id, (recipient_id,), message)


@dataclass(frozen=True, slots=True)
class Multicast(_Direct):
    group_size: int = 32
    name = "multicast"

    def __post_init__(self) -> None:
        if self.group_size < 1:
            raise ValueError("group_size must be positive")

    def start(self, source: Node, network: Network, message: Message) -> None:
        for offset in range(0, len(source.peers), self.group_size):
            network.send(
                source.node_id,
                source.peers[offset : offset + self.group_size],
                message,
            )


class Broadcast(_Direct):
    name = "broadcast"

    def start(self, source: Node, network: Network, message: Message) -> None:
        network.send(source.node_id, source.peers, message)

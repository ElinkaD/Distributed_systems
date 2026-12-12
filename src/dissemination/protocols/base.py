"""Small interface shared by direct and periodic strategies."""

import random
from typing import Protocol

import simpy

from dissemination.model import Message, Node
from dissemination.network import Network


class DisseminationProtocol(Protocol):
    name: str

    def attach(
        self,
        node: Node,
        env: simpy.Environment,
        network: Network,
        message_id: str,
        rng: random.Random,
    ) -> None: ...

    def start(self, source: Node, network: Network, message: Message) -> None: ...

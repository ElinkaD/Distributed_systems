import random

import pytest
import simpy

from dissemination.model import Message, Node
from dissemination.network import Network, NetworkConfig
from dissemination.protocols.direct import Broadcast, Multicast, Unicast


@pytest.mark.parametrize(
    ("protocol", "logical_sends"),
    [(Unicast(), 9), (Multicast(4), 3), (Broadcast(), 1)],
)
def test_direct_strategies_reach_every_recipient(protocol, logical_sends):
    env = simpy.Environment()
    nodes = {
        index: Node(index, tuple(other for other in range(10) if other != index))
        for index in range(10)
    }
    network = Network(env, nodes, NetworkConfig(0, 1, 1, 10), random.Random(1), random.Random(2))
    message = Message("update", 0, b"payload")
    nodes[0].receive(message, 0)
    protocol.start(nodes[0], network, message)
    env.run(until=100)
    assert all("update" in nodes[index].known_messages for index in range(1, 10))
    assert network.stats.logical_sends == logical_sends
    assert network.stats.recipient_copies == 9
    assert network.stats.delivered_copies == 9
    assert network.stats.bytes_sent == logical_sends * message.size_bytes
    assert network.stats.recipient_bytes == 9 * message.size_bytes


def test_multicast_partition_covers_tail_group_once():
    source = Node(0, tuple(range(1, 10)))
    env = simpy.Environment()
    nodes = {0: source, **{index: Node(index, ()) for index in range(1, 10)}}
    network = Network(env, nodes, NetworkConfig(0, 0, 0, 10), random.Random(1), random.Random(2))
    Multicast(4).start(source, network, Message("m", 0, b"x"))
    assert [item.recipients for item in network.queues[0].items] == [
        (1, 2, 3, 4),
        (5, 6, 7, 8),
        (9,),
    ]

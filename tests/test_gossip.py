import random

import pytest
import simpy

from dissemination.model import Message, Node
from dissemination.network import Network, NetworkConfig
from dissemination.protocols.gossip import GossipPull, GossipPush, GossipPushPull


@pytest.mark.parametrize("protocol_type", [GossipPush, GossipPull, GossipPushPull])
def test_gossip_variants_deliver_on_two_nodes(protocol_type):
    env = simpy.Environment()
    nodes = {0: Node(0, (1,)), 1: Node(1, (0,))}
    network = Network(env, nodes, NetworkConfig(0, 1, 1, 10), random.Random(1), random.Random(2))
    message = Message("update", 0, b"payload")
    nodes[0].receive(message, 0)
    protocol = protocol_type(fanout=1, interval_ms=2)
    for node in nodes.values():
        protocol.attach(node, env, network, message.message_id, random.Random(node.node_id))
    protocol.start(nodes[0], network, message)
    env.run(until=30)
    assert nodes[1].known_messages["update"] == message
    if protocol_type is not GossipPush:
        assert network.stats.logical_sends >= 2


def test_fanout_is_unique_and_excludes_self():
    node = Node(0, (1, 2, 3, 4))
    targets = GossipPush(fanout=3)._targets(node, random.Random(7))
    assert len(targets) == 3
    assert len(set(targets)) == 3
    assert 0 not in targets


def test_gossip_does_not_send_from_crashed_node():
    env = simpy.Environment()
    nodes = {0: Node(0, (1,)), 1: Node(1, (0,))}
    network = Network(env, nodes, NetworkConfig(0, 0, 0, 10), random.Random(1), random.Random(2))
    nodes[0].receive(Message("m", 0, b"x"), 0)
    nodes[0].crash()
    GossipPush(1, 1).attach(nodes[0], env, network, "m", random.Random(1))
    env.run(until=5)
    assert network.stats.logical_sends == 0

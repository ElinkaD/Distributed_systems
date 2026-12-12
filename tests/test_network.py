import random

import simpy

from dissemination.model import Message, Node
from dissemination.network import Network, NetworkConfig


def make_network(config: NetworkConfig, node_count: int = 3):
    env = simpy.Environment()
    nodes = {
        node_id: Node(node_id, tuple(other for other in range(node_count) if other != node_id))
        for node_id in range(node_count)
    }
    arrivals = []
    network = Network(
        env,
        nodes,
        config,
        random.Random(1),
        random.Random(2),
        lambda node_id, message, at_ms, is_new: arrivals.append((node_id, at_ms, is_new)),
    )
    return env, nodes, network, arrivals


def test_delivery_without_loss_and_deduplication():
    env, nodes, network, arrivals = make_network(NetworkConfig(0, 5, 5, 10))
    message = Message("m", 0, b"x" * 1024)
    network.send(0, [1], message)
    network.send(0, [1], message)
    env.run(until=100)
    assert "m" in nodes[1].known_messages
    assert [entry[2] for entry in arrivals] == [True, False]
    assert network.stats.duplicate_data_copies == 1


def test_total_packet_loss():
    env, nodes, network, _ = make_network(NetworkConfig(1, 0, 0, 10))
    network.send(0, [1, 2], Message("m", 0, b"x"))
    env.run(until=10)
    assert not nodes[1].known_messages and not nodes[2].known_messages
    assert network.stats.lost_copies == 2


def test_crashed_node_cannot_send_or_receive():
    env, nodes, network, _ = make_network(NetworkConfig(0, 1, 1, 10))
    nodes[1].crash()
    assert not network.send(1, [2], Message("other", 1, b"x"))
    network.send(0, [1], Message("m", 0, b"x"))
    env.run(until=10)
    assert not nodes[1].known_messages
    assert network.stats.failed_recipient_copies == 1


def test_queue_bandwidth_and_latency():
    env, _, network, arrivals = make_network(NetworkConfig(0, 5, 5, 1))
    message = Message("m", 0, b"x" * 936)  # 1000 bytes including the header
    network.send(0, [1], message)
    network.send(0, [2], message)
    env.run(until=30)
    assert [round(at_ms, 6) for _, at_ms, _ in arrivals] == [13.0, 21.0]
    assert network.stats.logical_sends == 2
    assert network.stats.bytes_sent == 2000

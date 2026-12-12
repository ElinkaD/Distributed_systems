from dataclasses import replace

import pytest

from dissemination.metrics import MetricsCollector
from dissemination.model import Message
from dissemination.network import NetworkConfig
from dissemination.simulation import Simulation, SimulationConfig


def test_thresholds_and_missing_values():
    collector = MetricsCollector(0)
    for node_id, at_ms in [(1, 1.0), (2, 2.0), (3, 3.0), (4, 4.0)]:
        collector.on_delivery(node_id, Message("m", 0), at_ms, True)
    targets = tuple(range(1, 6))
    assert collector.coverage(targets) == 0.8
    assert collector.threshold_times(targets) == {
        "t50": 3.0,
        "t90": None,
        "t99": None,
        "t100": None,
    }
    assert [value for _, value in collector.series(targets, 5, 1)] == [0, 0.2, 0.4, 0.6, 0.8, 0.8]


@pytest.mark.parametrize("algorithm", ["unicast", "multicast", "broadcast"])
def test_direct_simulation_without_loss(algorithm):
    config = SimulationConfig(
        algorithm=algorithm,
        node_count=128,
        duration_ms=1000,
        network=NetworkConfig(0, 1, 1, 10),
    )
    result = Simulation(config).run()
    assert result.coverage_all == 1
    assert result.all_times["t100"] is not None
    assert len(result.received_at) == 127


def test_initial_faults_have_fixed_target_denominators():
    config = SimulationConfig(
        algorithm="broadcast",
        node_count=11,
        failed_fraction=0.2,
        duration_ms=100,
        network=NetworkConfig(0, 1, 1, 10),
    )
    result = Simulation(config).run()
    assert result.target_count == 10
    assert result.survivor_count == 8
    assert result.coverage_all == 0.8
    assert result.coverage_survivor == 1.0
    assert result.all_times["t100"] is None
    assert result.survivor_times["t100"] is not None


def test_seed_replays_and_algorithm_order_do_not_change_scenario():
    config = SimulationConfig(
        algorithm="gossip_push_pull", node_count=24, duration_ms=1000, failed_fraction=0.2, seed=19
    )
    first = Simulation(config).run()
    Simulation(replace(config, algorithm="unicast")).run()
    second = Simulation(config).run()
    assert first.source_id == second.source_id
    assert first.failed_ids == second.failed_ids
    assert first.received_at == second.received_at
    assert first.logical_sends == second.logical_sends
    assert first.source_id not in first.failed_ids


def test_reusing_simulation_does_not_reuse_node_state():
    simulation = Simulation(
        SimulationConfig(algorithm="gossip_pull", node_count=16, duration_ms=1000, seed=17)
    )
    first = simulation.run()
    second = simulation.run()
    assert first.received_at == second.received_at
    assert first.sends_by_node == second.sends_by_node


def test_no_protocol_can_deliver_through_total_loss():
    config = SimulationConfig(
        algorithm="gossip_pull",
        node_count=16,
        duration_ms=1000,
        network=NetworkConfig(loss_probability=1),
    )
    result = Simulation(config).run()
    assert result.coverage_all == 0
    assert all(value is None for value in result.all_times.values())


def test_coverage_and_threshold_invariants():
    simulation = Simulation(
        SimulationConfig(algorithm="gossip_push", node_count=32, duration_ms=2000, seed=8)
    )
    result = simulation.run()
    assert 0 <= result.coverage_all <= 1
    assert 0 <= result.coverage_survivor <= 1
    assert len(result.received_at) <= result.target_count
    attained = [value for value in result.all_times.values() if value is not None]
    assert attained == sorted(attained)
    assert simulation.collector is not None
    targets = tuple(node_id for node_id in range(32) if node_id != result.source_id)
    coverage = [value for _, value in simulation.collector.series(targets, 2000, 50)]
    assert coverage == sorted(coverage)

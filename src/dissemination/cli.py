"""Command-line entry points for individual runs and experiment suites."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from dissemination.experiments.runner import ExperimentRunner, load_config
from dissemination.simulation import ALGORITHMS, Simulation


def main() -> None:
    parser = argparse.ArgumentParser(description="Distributed Information Dissemination Lab")
    commands = parser.add_subparsers(dest="command", required=True)
    single = commands.add_parser("run", help="run one configured simulation")
    single.add_argument("--config", type=Path, default=Path("configs/base.yaml"))
    single.add_argument("--algorithm", choices=ALGORITHMS)
    single.add_argument("--seed", type=int)
    suite = commands.add_parser("experiments", help="run a YAML experiment suite")
    suite.add_argument("--config", type=Path, default=Path("configs/smoke.yaml"))
    suite.add_argument("--output", type=Path, default=Path("results/smoke"))
    suite.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.command == "run":
        config = load_config(args.config)
        if args.algorithm:
            config = replace(config, algorithm=args.algorithm)
        if args.seed is not None:
            config = replace(config, seed=args.seed)
        result = Simulation(config).run()
        print(json.dumps(result.row(), indent=2, default=str))
    else:
        count = ExperimentRunner(args.config, args.output).run(workers=args.workers)
        print(f"completed {count} runs in {args.output}")


if __name__ == "__main__":
    main()

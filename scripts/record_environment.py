"""Record the local interpreter and dependency versions alongside a suite."""

import argparse
import platform
from importlib.metadata import version
from pathlib import Path

import yaml

PACKAGES = ("simpy", "numpy", "pandas", "matplotlib", "plotly", "streamlit", "PyYAML")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("results_dir", type=Path)
    args = parser.parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    environment = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {name: version(name) for name in PACKAGES},
    }
    (args.results_dir / "environment.yaml").write_text(
        yaml.safe_dump(environment, sort_keys=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()

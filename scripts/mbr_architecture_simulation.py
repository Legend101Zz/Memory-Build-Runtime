"""CLI wrapper around `mbr.testing.architecture_simulation`.

The actual simulation lives in the library so it can be imported, tested, and
reused. This script just parses arguments, runs `run_simulation`, and prints the
output path.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from mbr.testing.architecture_simulation import SimulationConfig, run_simulation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/tmp/mbr-architecture-sim"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/architecture-review/simulation-results.json"),
    )
    parser.add_argument("--stress-events", type=int, default=2000)
    parser.add_argument("--stress-artifacts", type=int, default=180)
    args = parser.parse_args()
    config = SimulationConfig(
        root=args.root,
        output=args.output,
        stress_events=args.stress_events,
        stress_artifacts=args.stress_artifacts,
    )
    run_simulation(config)
    print(f"Wrote simulation results to {args.output}")


if __name__ == "__main__":
    main()

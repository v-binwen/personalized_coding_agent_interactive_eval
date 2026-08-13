"""CLI for generating a persona database.

Usage:
    python -m src.personas --count 100 --seed 0 --out persona/examples/personas.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .generator import Distribution, PersonaGenerator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a User Simulation database.")
    parser.add_argument("--count", "-n", type=int, default=50, help="number of personas")
    parser.add_argument("--seed", "-s", type=int, default=None, help="random seed")
    parser.add_argument(
        "--out", "-o", type=Path, default=Path("personas.json"), help="output JSON path"
    )
    parser.add_argument(
        "--distribution",
        "-d",
        type=Path,
        default=None,
        help="optional JSON file of per-attribute value weights",
    )
    args = parser.parse_args(argv)

    distribution = None
    if args.distribution is not None:
        weights = json.loads(args.distribution.read_text(encoding="utf-8"))
        distribution = Distribution(weights=weights)

    generator = PersonaGenerator(distribution=distribution, seed=args.seed)
    personas = generator.generate_database(args.count)
    path = generator.save_database(personas, args.out)
    print(f"Wrote {len(personas)} personas to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Generate a large, conflict-filtered persona-v1 dataset as gzip JSONL shards."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

PERSONA_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PERSONA_ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

from src.personas import ConflictRuleSet, PersonaGenerator, SCHEMA_VERSION


DEFAULT_RULES = PERSONA_ROOT / "persona_data" / "conflict_rules" / "conflict_rules.json"
DEFAULT_OUTPUT = PERSONA_ROOT / "persona_data" / "generated" / "persona-v1-seed-20260805"


class ShardWriter:
    def __init__(self, output_dir: Path, shard_size: int) -> None:
        self.output_dir = output_dir
        self.shard_size = shard_size
        self.shards: list[dict[str, Any]] = []
        self._stream: IO[str] | None = None
        self._partial_path: Path | None = None
        self._final_path: Path | None = None
        self._rows = 0

    def write(self, record: dict[str, Any]) -> None:
        if self._stream is None:
            self._open()
        assert self._stream is not None
        self._stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
        self._stream.write("\n")
        self._rows += 1
        if self._rows == self.shard_size:
            self._close()

    def close(self) -> None:
        if self._stream is not None:
            self._close()

    def _open(self) -> None:
        index = len(self.shards)
        self._final_path = self.output_dir / f"accepted-{index:05d}.jsonl.gz"
        self._partial_path = self._final_path.with_suffix(self._final_path.suffix + ".partial")
        self._stream = gzip.open(self._partial_path, "wt", encoding="utf-8", compresslevel=6)
        self._rows = 0

    def _close(self) -> None:
        assert self._stream is not None
        assert self._partial_path is not None
        assert self._final_path is not None
        self._stream.close()
        self._partial_path.rename(self._final_path)
        self.shards.append({"path": self._final_path.name, "rows": self._rows})
        self._stream = None
        self._partial_path = None
        self._final_path = None
        self._rows = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial-candidates", type=int, default=25_000_000)
    parser.add_argument("--minimum-accepted", type=int, default=1_000_000)
    parser.add_argument("--seed", type=int, default=20260805)
    parser.add_argument("--shard-size", type=int, default=100_000)
    parser.add_argument("--progress-every", type=int, default=1_000_000)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.initial_candidates <= 0 or args.minimum_accepted <= 0:
        raise ValueError("candidate and accepted counts must be positive")
    if args.shard_size <= 0 or args.progress_every <= 0:
        raise ValueError("shard size and progress interval must be positive")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    if any(args.output_dir.iterdir()):
        raise FileExistsError(f"output directory is not empty: {args.output_dir}")

    rules = ConflictRuleSet.load(args.rules)
    generator = PersonaGenerator(seed=args.seed)
    writer = ShardWriter(args.output_dir, args.shard_size)
    rejection_counts: Counter[str] = Counter()
    rejection_severity: Counter[str] = Counter()
    candidates = 0
    accepted = 0
    started_at = datetime.now(timezone.utc)
    start = time.perf_counter()

    try:
        while candidates < args.initial_candidates or accepted < args.minimum_accepted:
            persona = generator.generate_one(candidates)
            record = persona.to_dict()
            match = rules.first_match(record)
            candidates += 1
            if match is None:
                writer.write(record)
                accepted += 1
            else:
                rejection_counts[match.rule_id] += 1
                rejection_severity[match.severity] += 1

            if candidates % args.progress_every == 0:
                elapsed = time.perf_counter() - start
                print(
                    f"candidates={candidates:,} accepted={accepted:,} "
                    f"rate={accepted / candidates:.3%} speed={candidates / elapsed:,.0f}/s",
                    flush=True,
                )
    finally:
        writer.close()

    elapsed = time.perf_counter() - start
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "rule_set_version": rules.version,
        "seed": args.seed,
        "started_at": started_at.isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": elapsed,
        "initial_candidates": args.initial_candidates,
        "minimum_accepted": args.minimum_accepted,
        "candidates_generated": candidates,
        "accepted": accepted,
        "rejected": candidates - accepted,
        "acceptance_rate": accepted / candidates,
        "candidate_rate_per_second": candidates / elapsed,
        "accepted_rate_per_second": accepted / elapsed,
        "rejections_by_severity": dict(rejection_severity),
        "first_match_rejections_by_rule": dict(rejection_counts.most_common()),
        "shard_size": args.shard_size,
        "compression": "gzip",
        "format": "one Persona.to_dict() JSON object per line",
        "shards": writer.shards,
    }
    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        f"complete: candidates={candidates:,} accepted={accepted:,} "
        f"rate={accepted / candidates:.3%} elapsed={elapsed / 60:.1f}m",
        flush=True,
    )
    print(f"manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
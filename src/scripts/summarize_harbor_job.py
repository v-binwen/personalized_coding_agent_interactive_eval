#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def reward_key(trial_result: dict) -> str:
    if trial_result.get("exception_info"):
        return "exception:" + str(trial_result["exception_info"].get("exception_type") or "unknown")
    rewards = ((trial_result.get("verifier_result") or {}).get("rewards") or {})
    return "reward=" + str(rewards.get("reward"))


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: summarize_harbor_job.py JOB_DIR", file=sys.stderr)
        return 2
    job = Path(sys.argv[1])
    rows = []
    counts: Counter[str] = Counter()
    examples: dict[str, list[str]] = defaultdict(list)
    for result_path in sorted(job.glob("*/result.json")):
        data = json.loads(result_path.read_text())
        key = reward_key(data)
        trial = result_path.parent.name
        counts[key] += 1
        if len(examples[key]) < 10:
            examples[key].append(trial)
        rows.append({"trial": trial, "task": data.get("task_name"), "status": key})

    out_dir = Path("data/swebench_verified_validation")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = job.name
    (out_dir / f"{stem}.json").write_text(
        json.dumps(
            {
                "job": str(job),
                "n_finished_trials": len(rows),
                "counts": dict(sorted(counts.items())),
                "examples": {k: v for k, v in sorted(examples.items())},
                "rows": rows,
            },
            indent=2,
        )
    )
    (out_dir / f"{stem}.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows)
    )
    print("job", job)
    print("finished", len(rows))
    for key, count in sorted(counts.items()):
        print(key, count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

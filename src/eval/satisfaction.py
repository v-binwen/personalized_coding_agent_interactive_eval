#!/usr/bin/env python3
"""satisfaction.py — the persona-conditioned UX evaluation entry point.

The grader preserves the existing post-hoc same-persona satisfaction questionnaire and
also runs a blind third-person UX judge over the same frozen rubric episodes. Objective
verification remains a separate channel.

That grading logic already lives in src/task-generator/_lib/eval.py. This file is the thin
src/eval/ entry that makes the pipeline actually *start* on its own:

  • resolves the gho_ token the same way the rest of the pipeline does (adk-measurement/.env),
    so you don't have to export anything by hand, then
  • delegates to _lib/eval.py to grade every trial in a Harbor job (newest job by default).

It deliberately does NOT re-implement the questionnaire — _lib/eval.py owns that, so the two
never drift. Run this after the persona→Copilot-CLI run (src/harbor/run_persona, or
`src/scripts/task-gen.py run`) has produced a job under data/jobs/.

Usage:
    python3 src/eval/satisfaction.py                 # grade the newest job
    python3 src/eval/satisfaction.py <job-dir>       # grade a specific job
    python3 src/eval/satisfaction.py --model copilot:auto
    python3 src/eval/satisfaction.py --dry-run       # list trials + rubric, no CAPI / no writes
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]          # .../UserSimulation
LIB = REPO_ROOT / "src" / "task-generator" / "_lib"
TASK_GEN = REPO_ROOT / "src" / "scripts" / "task-gen.py"
sys.path.insert(0, str(REPO_ROOT))


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ensure_token_env() -> None:
    """Resolve the gho_ token like the pipeline does (reuse task-gen.py's ensure_adk_env),
    so this entry point starts on its own without a manual export. No-op if already set."""
    if os.environ.get("CC_GITHUB_COPILOT_TOKEN") or os.environ.get("GITHUB_COPILOT_TOKEN") or os.environ.get("CC_ADK_ENV"):
        return
    try:
        _load(TASK_GEN, "_taskgen").ensure_adk_env()
    except Exception as e:
        print(f"(could not auto-resolve token via task-gen.py: {e}; relying on env)", file=sys.stderr)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="grade a Harbor job by the simulated-user satisfaction questionnaire (src/eval entry)")
    ap.add_argument("job_dir", nargs="?", default=None, help="job dir under data/jobs (default: newest)")
    ap.add_argument("--model", default="copilot:auto", help="same-persona post-hoc evaluator model")
    ap.add_argument("--independent-model", default=None, help="blind independent UX judge model")
    ap.add_argument("--no-independent-judge", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="list trials + rubric; no CAPI, no reward writes")
    args = ap.parse_args()

    if not args.dry_run:
        ensure_token_env()

    ev = _load(LIB / "eval.py", "_satisfaction_eval")     # the questionnaire grader (single source of truth)
    job = Path(args.job_dir) if args.job_dir else ev.latest_job()
    trials = [d for d in job.iterdir() if d.is_dir() and (d / "result.json").exists()]
    if not trials:
        sys.exit(f"no trials with result.json under {job}")

    print(f"job: {job}")
    not_good = 0
    for t in sorted(trials):
        v = ev.grade_trial(
            t,
            args.model,
            args.dry_run,
            independent_model=args.independent_model,
            enable_independent=not args.no_independent_judge,
        )
        if v.get("reward") is None:
            print(f"  {t.name:<42} DRY    rubric={v.get('rubric')}")
        else:
            print(
                f"  {t.name:<42} reward={v['reward']:<5} "
                f"(self={v.get('overall_satisfaction_score')}/5)  {v['summary']}"
            )
            if v["reward"] < 0.6:
                not_good += 1

    # exit non-zero if any trial came back dissatisfied — usable as a gate in a larger run
    sys.exit(1 if not_good else 0)


if __name__ == "__main__":
    main()

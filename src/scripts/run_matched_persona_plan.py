#!/usr/bin/env python3
"""Run adapted tasks with one matched persona per task.

The input plan is produced by the task-persona selection step and contains:
  task_name / task_path / source_instance_id / selected_persona_id

This runner intentionally launches one Harbor job per unit because run_persona.py
currently accepts one PERSONA_ID per run. Each job is then satisfaction-graded and
visualized independently.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


REPO_TOP = Path(__file__).resolve().parents[2]
DEFAULT_PLAN = REPO_TOP / "paper_material/official_task_matched_persona_run_plan.json"
DEFAULT_PERSONA_DB = REPO_TOP / "persona/persona_data/generated/persona-v1-seed-20260805"


def task_filter(task_name: str, task_path: str) -> str:
    if task_name:
        return task_name.rsplit("/", 1)[-1]
    return Path(task_path).name


def run_cmd(cmd: list[str], env: dict[str, str], dry_run: bool) -> int:
    shown = " ".join(cmd)
    print("+ " + shown, flush=True)
    if dry_run:
        return 0
    return subprocess.run(cmd, env=env, cwd=REPO_TOP).returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    ap.add_argument("--persona-db", type=Path, default=DEFAULT_PERSONA_DB)
    ap.add_argument("--task-dir", default="src/harbor/persona-official-tasks")
    ap.add_argument("--job-prefix", default="matched-persona-official")
    ap.add_argument("--user-model", default="claude-opus-4-8")
    ap.add_argument("--sut-model", default="gpt-5.6-luna")
    ap.add_argument("--eval-model", default="claude-opus-4-8")
    ap.add_argument("--max-turns", default="6")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only-source-id", action="append", default=[])
    ap.add_argument("--skip-eval", action="store_true")
    ap.add_argument("--skip-viz", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    plan_path = args.plan if args.plan.is_absolute() else REPO_TOP / args.plan
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    tasks = plan.get("tasks") or []
    if args.only_source_id:
        wanted = set(args.only_source_id)
        tasks = [t for t in tasks if t.get("source_instance_id") in wanted]
    if args.limit:
        tasks = tasks[: args.limit]

    env_base = os.environ.copy()
    env_base.setdefault("PYTHONPYCACHEPREFIX", "/private/tmp/codex_pycache")
    summary: list[dict] = []
    for index, item in enumerate(tasks, 1):
        source_id = item["source_instance_id"]
        persona_id = item["selected_persona_id"]
        filt = task_filter(item.get("task_name", ""), item.get("task_path", ""))
        job_name = f"{args.job_prefix}-{index:02d}-{filt}-{persona_id}"
        print(f"\n=== {index}/{len(tasks)} {source_id} x {persona_id} ===", flush=True)

        env = env_base.copy()
        env.update({
            "AGENT": "user-enabled-copilot",
            "USER_SIMULATOR_BACKEND": "claude-code",
            "USER_MODEL": args.user_model,
            "SUT_MODEL": args.sut_model,
            "TASK_DIR": args.task_dir,
            "PERSONA": filt,
            "PERSONA_DB": str(args.persona_db),
            "PERSONA_ID": persona_id,
            "PERSONA_SCENARIO": "terminal",
            "WORKERS": "1",
            "MAX_TURNS": args.max_turns,
            "VIZ": "0",
            "JOB_NAME": job_name,
        })
        rc = run_cmd([sys.executable, "-m", "src.scripts.run_persona"], env, args.dry_run)
        job_dir = REPO_TOP / "data/jobs" / job_name
        row = {
            "source_instance_id": source_id,
            "task_filter": filt,
            "persona_id": persona_id,
            "job_name": job_name,
            "job_dir": str(job_dir),
            "run_returncode": rc,
        }
        if rc == 0 and not args.skip_eval:
            rc_eval = run_cmd(
                [sys.executable, "src/task-generator/_lib/eval.py", str(job_dir), "--model", args.eval_model],
                env,
                args.dry_run,
            )
            row["eval_returncode"] = rc_eval
        if rc == 0 and not args.skip_viz:
            rc_viz = run_cmd(
                [sys.executable, "src/harbor/viz_case.py", str(job_dir)],
                env,
                args.dry_run,
            )
            row["viz_returncode"] = rc_viz
        summary.append(row)

    out = REPO_TOP / "paper_material" / f"{args.job_prefix}_run_summary.json"
    if not args.dry_run:
        out.write_text(json.dumps({"plan": str(plan_path), "runs": summary}, indent=2), encoding="utf-8")
        print(f"\nwrote {out.relative_to(REPO_TOP)}")
    return 0 if all(row.get("run_returncode") == 0 for row in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())

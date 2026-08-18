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
import concurrent.futures
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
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


def objective_metrics(job_dir: Path) -> dict:
    reward_paths = sorted(job_dir.glob("*/verifier/reward.json"))
    if len(reward_paths) != 1:
        return {"objective_recorded": False}
    try:
        reward = json.loads(reward_paths[0].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"objective_recorded": False}
    value = reward.get("reward")
    return {
        "objective_recorded": True,
        "objective_reward": value,
        "objective_success": value == 1,
        "f2p_passed": reward.get("f2p_passed"),
        "f2p_total": reward.get("f2p_total"),
        "f2p": reward.get("f2p"),
        "p2p_passed": reward.get("p2p_passed"),
        "p2p_total": reward.get("p2p_total"),
        "p2p": reward.get("p2p"),
        "partial": reward.get("partial"),
    }


def _task_success_score(
    verifier: dict, key: str, legacy_keys: tuple[str, ...]
) -> int | None:
    score = verifier.get(key)
    if isinstance(score, int) and 1 <= score <= 5:
        return score
    for legacy_key in legacy_keys:
        legacy_score = verifier.get(legacy_key)
        if legacy_score in (0, 1):
            return 5 if legacy_score == 1 else 1
    return None


def interaction_metrics(job_dir: Path, run_returncode: int = 0) -> dict:
    defaults = {
        "trajectory_recorded": False,
        "truncated": False,
        "evaluation_eligible": None,
        "grace_turns_used": 0,
        "hard_cap_reached": False,
        "stop_reason": None,
        "stop_outcome": (
            "infrastructure_failure" if run_returncode != 0 else None
        ),
        "trajectory_experience_score": None,
        "atomic_criteria_score_self": None,
        "persona_preference_score_self": None,
        "atomic_criteria_score_independent": None,
        "persona_preference_score_independent": None,
        "independent_predicted_satisfaction_score": None,
        "independent_predicted_task_success_score": None,
        "user_perceived_task_success_score": None,
        "overall_satisfaction_score": None,
        "terminal_acceptance_score": None,
        "diagnostic_trajectory_experience_score": None,
        "diagnostic_user_perceived_task_success_score": None,
        "diagnostic_overall_satisfaction_score": None,
        "diagnostic_terminal_acceptance_score": None,
    }
    result_paths = sorted(job_dir.glob("*/result.json"))
    if len(result_paths) != 1:
        return defaults
    try:
        result = json.loads(result_paths[0].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return defaults

    metadata = (result.get("agent_result") or {}).get("metadata") or {}
    verifier = result.get("verifier_result") or {}
    diagnostic_acceptance = verifier.get("diagnostic_terminal_acceptance") or {}
    diagnostic_satisfaction = verifier.get("diagnostic_overall_satisfaction") or {}
    stop_reason = metadata.get("stop_reason")
    truncated = bool(metadata.get("truncated") or verifier.get("truncated"))
    stop_outcome = metadata.get("stop_outcome")
    if not stop_outcome:
        if run_returncode != 0:
            stop_outcome = "infrastructure_failure"
        elif truncated or str(stop_reason or "").startswith("hard_max_turns_pending_"):
            stop_outcome = "hard_cap_pending_followup"
        elif "timeout" in str(stop_reason or "").lower():
            stop_outcome = "timeout"
        elif str(stop_reason or "").startswith("simulated_user_done_"):
            stop_outcome = "user_accepted"
        else:
            stop_outcome = "normal_completion"
    eligible = verifier.get("evaluation_eligible")
    if eligible is None and metadata:
        eligible = not truncated
    return {
        "trajectory_recorded": bool(metadata),
        "truncated": truncated,
        "evaluation_eligible": eligible,
        "grace_turns_used": int(metadata.get("grace_turns_used") or 0),
        "hard_cap_reached": truncated,
        "stop_reason": stop_reason,
        "stop_outcome": stop_outcome,
        "trajectory_experience_score": verifier.get("trajectory_experience_score"),
        "atomic_criteria_score_self": verifier.get("atomic_criteria_score_self"),
        "persona_preference_score_self": verifier.get(
            "persona_preference_score_self"
        ),
        "atomic_criteria_score_independent": verifier.get(
            "atomic_criteria_score_independent"
        ),
        "persona_preference_score_independent": verifier.get(
            "persona_preference_score_independent"
        ),
        "independent_predicted_satisfaction_score": verifier.get(
            "independent_predicted_satisfaction_score"
        ),
        "independent_predicted_task_success_score": _task_success_score(
            verifier,
            "independent_predicted_task_success_score",
            ("independent_predicted_issue_resolution_score",),
        ),
        "user_perceived_task_success_score": _task_success_score(
            verifier,
            "user_perceived_task_success_score",
            (
                "user_perceived_issue_resolution_score",
                "perceived_task_completion_score",
            ),
        ),
        "overall_satisfaction_score": verifier.get("overall_satisfaction_score"),
        "terminal_acceptance_score": verifier.get("terminal_acceptance_score"),
        "diagnostic_trajectory_experience_score": verifier.get(
            "diagnostic_trajectory_experience_score"
        ),
        "diagnostic_user_perceived_task_success_score": _task_success_score(
            verifier,
            "diagnostic_user_perceived_task_success_score",
            (
                "diagnostic_user_perceived_issue_resolution_score",
                "diagnostic_perceived_task_completion_score",
            ),
        ),
        "diagnostic_overall_satisfaction_score": diagnostic_satisfaction.get(
            "score"
        ),
        "diagnostic_terminal_acceptance_score": diagnostic_acceptance.get("score"),
    }


def write_progress(out: Path, plan_path: Path, mode: str, total: int, rows: list[dict]) -> None:
    ordered = sorted(rows, key=lambda row: row["index"])
    run_successes = sum(row.get("run_returncode") == 0 for row in ordered)
    objective_rows = [row for row in ordered if row.get("objective_recorded")]
    objective_successes = sum(bool(row.get("objective_success")) for row in objective_rows)
    eligible_rows = [
        row for row in ordered if row.get("evaluation_eligible") is True
    ]
    experience_scores = [
        float(row["trajectory_experience_score"])
        for row in eligible_rows
        if isinstance(row.get("trajectory_experience_score"), (int, float))
    ]
    acceptance_scores = [
        float(row["terminal_acceptance_score"])
        for row in eligible_rows
        if isinstance(row.get("terminal_acceptance_score"), (int, float))
    ]
    overall_satisfaction_scores = [
        float(row["overall_satisfaction_score"])
        for row in eligible_rows
        if isinstance(row.get("overall_satisfaction_score"), (int, float))
    ]
    task_success_scores = [
        float(row["user_perceived_task_success_score"])
        for row in eligible_rows
        if isinstance(row.get("user_perceived_task_success_score"), int)
        and 1 <= row["user_perceived_task_success_score"] <= 5
    ]
    task_success_pairs = [
        row
        for row in eligible_rows
        if row.get("objective_recorded")
        and isinstance(row.get("user_perceived_task_success_score"), int)
        and 1 <= row["user_perceived_task_success_score"] <= 5
    ]
    task_success_when_objective_pass = [
        float(row["user_perceived_task_success_score"])
        for row in task_success_pairs
        if bool(row.get("objective_success"))
    ]
    task_success_when_objective_fail = [
        float(row["user_perceived_task_success_score"])
        for row in task_success_pairs
        if not bool(row.get("objective_success"))
    ]
    normalized_task_success_gaps = [
        (float(row["user_perceived_task_success_score"]) - 1.0) / 4.0
        - float(bool(row.get("objective_success")))
        for row in task_success_pairs
    ]
    outcome_counts: dict[str, int] = {}
    for row in ordered:
        outcome = row.get("stop_outcome")
        if outcome:
            outcome_counts[str(outcome)] = outcome_counts.get(str(outcome), 0) + 1
    payload = {
        "plan": str(plan_path),
        "mode": mode,
        "total": total,
        "completed": len(ordered),
        "remaining": total - len(ordered),
        "run_success_count": run_successes,
        "run_success_rate": run_successes / len(ordered) if ordered else None,
        "infrastructure_failure_count": len(ordered) - run_successes,
        "objective_recorded_count": len(objective_rows),
        "objective_success_count": objective_successes,
        "objective_success_rate": (
            objective_successes / len(objective_rows) if objective_rows else None
        ),
        "trajectory_recorded_count": sum(
            bool(row.get("trajectory_recorded")) for row in ordered
        ),
        "truncated_count": sum(bool(row.get("truncated")) for row in ordered),
        "evaluation_eligible_count": len(eligible_rows),
        "grace_turn_count": sum(
            int(row.get("grace_turns_used") or 0) > 0 for row in ordered
        ),
        "grace_turns_used_total": sum(
            int(row.get("grace_turns_used") or 0) for row in ordered
        ),
        "hard_cap_count": sum(bool(row.get("hard_cap_reached")) for row in ordered),
        "stop_outcome_counts": outcome_counts,
        "eligible_satisfaction_mean": (
            sum(experience_scores) / len(experience_scores)
            if experience_scores
            else None
        ),
        "eligible_terminal_acceptance_rate": (
            sum(acceptance_scores) / len(acceptance_scores)
            if acceptance_scores
            else None
        ),
        "eligible_overall_satisfaction_mean_1to5": (
            sum(overall_satisfaction_scores) / len(overall_satisfaction_scores)
            if overall_satisfaction_scores
            else None
        ),
        "eligible_overall_satisfaction_normalized": (
            sum((score - 1.0) / 4.0 for score in overall_satisfaction_scores)
            / len(overall_satisfaction_scores)
            if overall_satisfaction_scores
            else None
        ),
        "eligible_user_perceived_task_success_mean_1to5": (
            sum(task_success_scores) / len(task_success_scores)
            if task_success_scores
            else None
        ),
        "eligible_user_perceived_task_success_normalized": (
            sum((score - 1.0) / 4.0 for score in task_success_scores)
            / len(task_success_scores)
            if task_success_scores
            else None
        ),
        "objective_task_success_pair_count": len(task_success_pairs),
        "task_success_mean_when_objective_pass": (
            sum(task_success_when_objective_pass)
            / len(task_success_when_objective_pass)
            if task_success_when_objective_pass
            else None
        ),
        "task_success_mean_when_objective_fail": (
            sum(task_success_when_objective_fail)
            / len(task_success_when_objective_fail)
            if task_success_when_objective_fail
            else None
        ),
        "objective_task_success_mean_signed_gap": (
            sum(normalized_task_success_gaps)
            / len(normalized_task_success_gaps)
            if normalized_task_success_gaps
            else None
        ),
        "objective_task_success_mean_absolute_gap": (
            sum(abs(gap) for gap in normalized_task_success_gaps)
            / len(normalized_task_success_gaps)
            if normalized_task_success_gaps
            else None
        ),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "runs": ordered,
    }
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(out)
    objective_rate = payload["objective_success_rate"]
    objective_display = "n/a" if objective_rate is None else f"{objective_rate:.1%}"
    print(
        f"[progress] {len(ordered)}/{total} completed; "
        f"run_ok={run_successes}/{len(ordered)}; "
        f"objective_pass={objective_successes}/{len(objective_rows)} "
        f"({objective_display})",
        flush=True,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    ap.add_argument("--persona-db", type=Path, default=DEFAULT_PERSONA_DB)
    ap.add_argument("--task-dir", default="src/harbor/persona-official-tasks")
    ap.add_argument("--job-prefix", default="matched-persona-official")
    ap.add_argument("--user-model", default="claude-opus-4-8")
    ap.add_argument("--sut-model", default="gpt-5.6-luna")
    ap.add_argument("--eval-model", default="claude-code:claude-opus-4-8")
    ap.add_argument(
        "--independent-eval-model",
        default=None,
        help="blind independent persona-conditioned UX judge model",
    )
    ap.add_argument("--max-turns", default="8")
    ap.add_argument("--max-grace-turns", default="2")
    ap.add_argument("--user-timeout-sec", default="360")
    ap.add_argument("--code-timeout-sec", default="900")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only-source-id", action="append", default=[])
    ap.add_argument("--skip-eval", action="store_true")
    ap.add_argument("--skip-viz", action="store_true")
    ap.add_argument("--direct", action="store_true")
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
    if args.concurrency <= 0:
        raise SystemExit("--concurrency must be positive")

    default_task_dir = Path(args.task_dir)
    if not default_task_dir.is_absolute():
        default_task_dir = REPO_TOP / default_task_dir
    default_task_dir = default_task_dir.resolve(strict=True)
    for item in tasks:
        raw_task_path = item.get("task_path")
        task_path = Path(raw_task_path) if raw_task_path else default_task_dir
        if not task_path.is_absolute():
            task_path = REPO_TOP / task_path
        item["_resolved_task_path"] = str(task_path.resolve(strict=True))

    env_base = os.environ.copy()
    env_base.setdefault("PYTHONPYCACHEPREFIX", "/private/tmp/codex_pycache")

    def run_unit(index: int, item: dict) -> dict:
        source_id = item["source_instance_id"]
        persona_id = item["selected_persona_id"]
        filt = task_filter(item.get("task_name", ""), item.get("task_path", ""))
        suffix = filt if args.direct else f"{filt}-{persona_id}"
        job_name = f"{args.job_prefix}-{index:02d}-{suffix}"
        label = source_id if args.direct else f"{source_id} x {persona_id}"
        print(f"\n=== {index}/{len(tasks)} {label} ===", flush=True)

        env = env_base.copy()
        task_path = item["_resolved_task_path"]
        common_env = {
            "SUT_MODEL": args.sut_model,
            "TASK_DIR": task_path,
            "WORKERS": "1",
            "VIZ": "0",
            "JOB_NAME": job_name,
        }
        if args.direct:
            common_env.update(
                {
                    "AGENT": "preinstalled-copilot",
                    "MODEL": args.sut_model,
                    "PERSONA": "",
                    "PERSONA_DB": "",
                    "PERSONA_FILE": "",
                    "PERSONA_ID": "",
                    "PERSONA_SEED": "",
                }
            )
        else:
            common_env.update(
                {
                    "AGENT": "user-enabled-copilot",
                    "USER_SIMULATOR_BACKEND": "claude-code",
                    "USER_MODEL": args.user_model,
                    "PERSONA": "" if item.get("task_path") else filt,
                    "PERSONA_DB": str(args.persona_db),
                    "PERSONA_ID": persona_id,
                    "PERSONA_SCENARIO": "terminal",
                    "MAX_TURNS": args.max_turns,
                    "MAX_GRACE_TURNS": args.max_grace_turns,
                    "USER_TIMEOUT_SEC": args.user_timeout_sec,
                    "CODE_TIMEOUT_SEC": args.code_timeout_sec,
                }
            )
        env.update(common_env)
        rc = run_cmd([sys.executable, "-m", "src.scripts.run_persona"], env, args.dry_run)
        job_dir = REPO_TOP / "data/jobs" / job_name
        row = {
            "source_instance_id": source_id,
            "task_filter": filt,
            "task_dir": task_path,
            "job_name": job_name,
            "job_dir": str(job_dir),
            "run_returncode": rc,
        }
        if not args.direct:
            row["persona_id"] = persona_id
        if rc == 0 and not args.direct and not args.skip_eval:
            eval_cmd = [
                sys.executable,
                "src/task-generator/_lib/eval.py",
                str(job_dir),
                "--model",
                args.eval_model,
            ]
            if args.independent_eval_model:
                eval_cmd.extend(
                    ["--independent-model", args.independent_eval_model]
                )
            rc_eval = run_cmd(
                eval_cmd,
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
        if not args.dry_run:
            row.update(objective_metrics(job_dir))
            row.update(interaction_metrics(job_dir, rc))
        row["index"] = index
        return row

    summary: list[dict] = []
    out = REPO_TOP / "paper_material" / f"{args.job_prefix}_run_summary.json"
    if not args.dry_run:
        write_progress(
            out,
            plan_path,
            "direct" if args.direct else "simulator",
            len(tasks),
            summary,
        )
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        futures = [
            executor.submit(run_unit, index, item)
            for index, item in enumerate(tasks, 1)
        ]
        for future in concurrent.futures.as_completed(futures):
            summary.append(future.result())
            if not args.dry_run:
                write_progress(
                    out,
                    plan_path,
                    "direct" if args.direct else "simulator",
                    len(tasks),
                    summary,
                )
    summary.sort(key=lambda row: row["index"])

    if not args.dry_run:
        print(f"\nwrote {out.relative_to(REPO_TOP)}")
    return 0 if all(row.get("run_returncode") == 0 for row in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())

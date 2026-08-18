#!/usr/bin/env python3
"""Run generated task-generator datasets through Harbor.

This is the standalone bridge documented by src/task-generator/README.md:

    sync_dataset.py -> run_persona.py -> extract_cases.py -> eval.py -> viz

Environment variables remain compatible with ``task-gen.py run``:
AGENT, CATEGORY, TASK, TASK_ROOT, WORKERS, GRADE, VIZ, and EVAL_MODEL.
Command-line flags override their corresponding environment variables.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
LIB = REPO_ROOT / "src" / "task-generator" / "_lib"
HARBOR = REPO_ROOT / "src" / "harbor"
JOBS_DIR = REPO_ROOT / "data" / "jobs"
DEFAULT_TASK_ROOT = REPO_ROOT / "task"
DEFAULT_EVAL_MODEL = "claude-code:claude-opus-4-8"


@dataclass(frozen=True)
class Dataset:
    path: Path
    key: str
    cases: tuple[Path, ...]
    rubric_graded: bool


def _env_enabled(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off"}


def _case_has_rubric(case: Path) -> bool:
    return any(
        path.is_file()
        for path in (
            case / "rubric.json",
            case / "environment" / "rubric.json",
            case / "artifacts" / "rubric.json",
        )
    )


def discover_datasets(task_root: Path, category: str = "", task: str = "") -> list[Dataset]:
    """Find dirs that directly contain task cases and apply dataset/task filters."""
    dataset_dirs = {
        task_toml.parent.parent
        for task_toml in task_root.rglob("task.toml")
        if "_archive" not in task_toml.parts
    }
    datasets: list[Dataset] = []
    for dataset_dir in sorted(dataset_dirs):
        key = dataset_dir.relative_to(task_root).as_posix()
        if category and category.lower() not in key.lower():
            continue
        cases = tuple(
            case
            for case in sorted(dataset_dir.iterdir())
            if case.is_dir()
            and (case / "task.toml").is_file()
            and (not task or task.lower() in case.name.lower())
        )
        if not cases:
            continue
        rubric_flags = {_case_has_rubric(case) for case in cases}
        if len(rubric_flags) > 1:
            raise ValueError(
                f"dataset {key} mixes rubric-graded and objective-graded selected cases; "
                "run them with a narrower TASK filter"
            )
        datasets.append(
            Dataset(
                path=dataset_dir,
                key=key,
                cases=cases,
                rubric_graded=rubric_flags == {True},
            )
        )
    return datasets


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:80] or "dataset"


def _run(command: list[str], *, env: dict[str, str] | None = None, quiet: bool = False) -> int:
    shown = " ".join(command)
    print(f"+ {shown}", flush=True)
    kwargs: dict[str, object] = {"cwd": REPO_ROOT, "env": env}
    if quiet:
        kwargs.update({"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL})
    return subprocess.run(command, **kwargs).returncode


def _trial_results(job: Path) -> list[Path]:
    return sorted(job.glob("*/result.json"))


def _reward(result_path: Path) -> float | None:
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
        return (result.get("verifier_result") or {}).get("rewards", {}).get("reward")
    except (OSError, json.JSONDecodeError, AttributeError):
        return None


def _trial_errors(result_paths: list[Path]) -> list[str]:
    errors: list[str] = []
    for result_path in result_paths:
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            errors.append(f"{result_path.parent.name}: unreadable result ({error})")
            continue
        exception = result.get("exception_info")
        if exception:
            kind = exception.get("exception_type") or "unknown"
            message = str(exception.get("exception_message") or "").splitlines()[0]
            errors.append(f"{result_path.parent.name}: {kind}: {message[:300]}")
    return errors


def _print_summary(jobs: list[tuple[Dataset, Path]]) -> None:
    total = 0
    rewards: list[float] = []
    print("\n===== skill-task summary =====")
    for dataset, job in jobs:
        results = _trial_results(job)
        values = [_reward(path) for path in results]
        numeric = [float(value) for value in values if value is not None]
        total += len(results)
        rewards.extend(numeric)
        mean = sum(numeric) / len(numeric) if numeric else None
        display = "n/a" if mean is None else f"{mean:.3f}"
        print(f"  {dataset.key}: trials={len(results)} mean_reward={display} job={job}")
    overall = sum(rewards) / len(rewards) if rewards else None
    display = "n/a" if overall is None else f"{overall:.3f}"
    print(f"  total: trials={total} mean_reward={display}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--task-root",
        type=Path,
        default=Path(os.environ.get("TASK_ROOT", DEFAULT_TASK_ROOT)),
        help="generated task tree (default: task/ or TASK_ROOT)",
    )
    parser.add_argument(
        "--category",
        default=os.environ.get("CATEGORY", ""),
        help="case-insensitive substring filter over dataset paths",
    )
    parser.add_argument(
        "--task",
        default=os.environ.get("TASK", ""),
        help="case-insensitive substring filter over case names",
    )
    parser.add_argument("--agent", default=os.environ.get("AGENT", "claude-code"))
    parser.add_argument("--workers", type=int, default=int(os.environ.get("WORKERS", "2")))
    parser.add_argument(
        "--eval-model",
        default=os.environ.get("EVAL_MODEL", DEFAULT_EVAL_MODEL),
    )
    parser.add_argument("--job-prefix", default="skill-tasks")
    parser.add_argument(
        "--grade",
        action=argparse.BooleanOptionalAction,
        default=_env_enabled("GRADE", True),
        help="run satisfaction grading for rubric-graded datasets",
    )
    parser.add_argument(
        "--viz",
        action=argparse.BooleanOptionalAction,
        default=_env_enabled("VIZ", True),
    )
    parser.add_argument(
        "--extract",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="write CASE.txt transcripts",
    )
    parser.add_argument("--keep-going", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    task_root = args.task_root.expanduser()
    if not task_root.is_absolute():
        task_root = REPO_ROOT / task_root
    task_root = task_root.resolve()
    if not task_root.is_dir():
        print(f"task root does not exist: {task_root}", file=sys.stderr)
        return 2
    if args.workers <= 0:
        print("--workers must be positive", file=sys.stderr)
        return 2

    sync_cmd = [sys.executable, str(LIB / "sync_dataset.py"), "--path", str(task_root)]
    if args.dry_run:
        print("+ " + " ".join(sync_cmd))
    elif _run(sync_cmd) != 0:
        return 1

    try:
        datasets = discover_datasets(task_root, args.category, args.task)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    if not datasets:
        print(
            f"no matching datasets under {task_root} "
            f"(category={args.category or 'ALL'}, task={args.task or 'ALL'})",
            file=sys.stderr,
        )
        return 1

    print(f"datasets: {len(datasets)}")
    for dataset in datasets:
        grading = "satisfaction" if dataset.rubric_graded else "objective"
        print(f"  {dataset.key}: {len(dataset.cases)} case(s), grading={grading}")
    if args.dry_run:
        return 0

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    completed: list[tuple[Dataset, Path]] = []
    failed = False
    for index, dataset in enumerate(datasets, 1):
        job_name = f"{args.job_prefix}-{stamp}-{index:02d}-{_slug(dataset.key)}"
        job_dir = JOBS_DIR / job_name
        env = {
            **os.environ,
            "TASK_DIR": str(dataset.path),
            "PERSONA": args.task,
            "AGENT": args.agent,
            "WORKERS": str(args.workers),
            "JOB_NAME": job_name,
            "VIZ": "0",
            "PYTHONPATH": (
                str(REPO_ROOT)
                if not os.environ.get("PYTHONPATH")
                else str(REPO_ROOT) + os.pathsep + os.environ["PYTHONPATH"]
            ),
        }
        print(
            f"\n===== [{index}/{len(datasets)}] {dataset.key} "
            f"(agent={args.agent}, cases={len(dataset.cases)}) ====="
        )
        rc = _run([sys.executable, "-m", "src.scripts.run_persona"], env=env)
        results = _trial_results(job_dir) if job_dir.is_dir() else []
        trial_errors = _trial_errors(results)
        if rc != 0 or not results or trial_errors:
            print(
                f"ERROR: dataset {dataset.key} produced rc={rc}, "
                f"trials={len(results)}, trial_errors={len(trial_errors)}",
                file=sys.stderr,
            )
            for error in trial_errors:
                print(f"  {error}", file=sys.stderr)
            failed = True
            if not args.keep_going:
                break
            continue
        completed.append((dataset, job_dir))

        if args.extract:
            extract_rc = _run([sys.executable, str(HARBOR / "extract_cases.py"), str(job_dir)])
            if extract_rc != 0:
                print(f"WARNING: transcript extraction failed for {job_dir}", file=sys.stderr)

        if args.grade and dataset.rubric_graded and args.agent != "oracle":
            eval_rc = _run(
                [
                    sys.executable,
                    str(LIB / "eval.py"),
                    str(job_dir),
                    "--model",
                    args.eval_model,
                ]
            )
            if eval_rc != 0:
                print(f"ERROR: satisfaction grading failed for {job_dir}", file=sys.stderr)
                failed = True
                if not args.keep_going:
                    break

        if args.viz:
            viz_rc = _run(
                [sys.executable, str(HARBOR / "viz_case.py"), str(job_dir)],
                quiet=True,
            )
            if viz_rc == 0:
                print(f"  viz: file://{job_dir}/case-viz.html")
            else:
                print(f"WARNING: visualization failed for {job_dir}", file=sys.stderr)

    _print_summary(completed)
    return 1 if failed or len(completed) != len(datasets) else 0


if __name__ == "__main__":
    raise SystemExit(main())

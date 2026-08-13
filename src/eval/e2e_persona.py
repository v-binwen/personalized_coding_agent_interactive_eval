#!/usr/bin/env python3
"""e2e_persona.py — end-to-end test for the NEW persona-as-simulated-user pipeline.

Unlike a pytest-graded smoke test (synthesized-code tasks with an oracle solve.sh, asserting
reward==1.0), this exercises the CURRENT rubric-graded design end to end:

    1. inject a persona into a rubric-graded task        -> {{PERSONA}} filled (inject_persona.py)
    2. run it through Harbor with the REAL claude-code     -> the persona (a simulated USER) drives
       agent driving the REAL Copilot CLI against CAPI        the Copilot CLI in a real environment
    3. grade the transcript with the satisfaction rubric  -> eval.py asks the persona "satisfied?"
       (eval.py reads each task's rubric.json)               and writes a 0-1 reward per trial
    4. assert the satisfaction reward clears a threshold   -> the user was reasonably satisfied

Why a new script (the legacy one cannot test this):
  - new tasks ship NO solution/solve.sh, so --oracle is meaningless for them;
  - new tasks are rubric-graded: tests/test.sh writes a 0.0 PLACEHOLDER and eval.py fills the real
    reward on the host afterward — so asserting the in-Harbor reward (always 0.0) is wrong;
  - Harbor truncates + suffixes trial dir names (foo__skeptic01 -> foo__VW8A9P7), so matching a
    trial by persona-id fails; we iterate ALL trials in the fresh job instead.

This really drives the Copilot CLI and spends a small amount of CAPI tokens (no --oracle path).

Usage:
    python3 src/eval/e2e_persona.py \
        --task task/B-Exploration/codebase-qa/requests-html-qa-easy-where-is-xpath-def \
        --persona src/personas/profiles/dev_skeptical_senior.json
    python3 src/eval/e2e_persona.py --task <task> --min-reward 0.5
    python3 src/eval/e2e_persona.py --task <task> --dry-run      # inject only, no Harbor / no CAPI cost

Exit 0 = the simulated user was satisfied above threshold; non-zero = pipeline broke or low score.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]             # .../UserSimulation
LIB = REPO_ROOT / "src" / "task-generator" / "_lib"
JOBS_DIR = REPO_ROOT / "data" / "jobs"
PYBIN = sys.executable


def _say(step: str, ok: bool, detail: str = "") -> None:
    mark = "\033[32mPASS\033[0m" if ok else "\033[31mFAIL\033[0m"
    print(f"[{mark}] {step}" + (f" — {detail}" if detail else ""))


def fail(step: str, detail: str):
    _say(step, False, detail)
    sys.exit(1)


def seed_token_env() -> None:
    """Point CC_ADK_ENV at the adk-measurement .env that holds the gho_ token (same as the runners)."""
    if os.environ.get("CC_ADK_ENV") or os.environ.get("CC_GITHUB_COPILOT_TOKEN") or os.environ.get("GITHUB_COPILOT_TOKEN"):
        return
    for cand in (REPO_ROOT.parent.parent / "adk-measurement" / ".env",
                 REPO_ROOT.parent / "adk-measurement" / ".env"):
        if cand.exists():
            os.environ["CC_ADK_ENV"] = str(cand.resolve())
            return


def resolve_token() -> None:
    sys.path.insert(0, str(REPO_ROOT))
    try:
        from src.config import copilot_token, CAPI_BASE_URL
        tok = copilot_token()
    except Exception as e:  # noqa: BLE001
        fail("token resolves", str(e))
    if not tok.startswith("gho_"):
        fail("token resolves", f"non-gho_ token ({tok[:6]}...)")
    _say("token resolves", True, f"{tok[:7]}...({len(tok)} chars) -> {CAPI_BASE_URL}")


def inject(task: Path, persona: Path) -> tuple[str, Path]:
    """Fill {{PERSONA}} -> returns (category, injected_task_dir). category = the dataset dir name."""
    if not (task / "instruction.md").exists():
        fail("persona injected", f"no template task at {task}")
    if "_archive" in task.parts:
        fail("persona injected", "task is under _archive/ — tg run skips _archive; use a live task")
    r = subprocess.run([PYBIN, str(LIB / "inject_persona.py"),
                        "--task", str(task), "--persona", str(persona)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        fail("persona injected", (r.stderr or r.stdout).strip())
    pid = json.loads(persona.read_text()).get("id", persona.stem)
    out = task.parent / f"{task.name}__{pid}"
    if not out.exists() or "{{PERSONA}}" in (out / "instruction.md").read_text():
        fail("persona injected", "placeholder not filled")
    category = task.parent.name                       # dataset dir that directly holds the case
    _say("persona injected", True, f"{persona.name} -> {out.relative_to(REPO_ROOT)}")
    return category, out


def run_harbor(category: str, only: str) -> Path:
    """Drive the real pipeline (claude-code persona -> Copilot CLI). Returns the fresh job dir.

    `only` is a task-name glob passed to `tg run` (TASK=) so we run just the injected
    case, not every sibling in the dataset dir. Empty = run all cases in the category.
    """
    before = {p.name for p in JOBS_DIR.glob("persona-*")} if JOBS_DIR.exists() else set()
    env = dict(os.environ, CATEGORY=category, TASK=only, WORKERS="1", AGENT="claude-code")
    print(f"--- running Harbor (agent=claude-code, category={category}) — drives Copilot CLI, spends CAPI ---")
    r = subprocess.run([sys.executable, str(REPO_ROOT / "src" / "scripts" / "task-gen.py"), "run"],
                       cwd=str(REPO_ROOT), env=env, text=True)
    if r.returncode != 0:
        fail("harbor run", f"tg run exited {r.returncode}")
    after = sorted(JOBS_DIR.glob("persona-*"), key=lambda p: p.stat().st_mtime)
    fresh = [p for p in after if p.name not in before]
    job = fresh[-1] if fresh else (after[-1] if after else None)
    if not job:
        fail("harbor run", "no job dir produced")
    _say("harbor run", True, job.name)
    return job


def _already_graded(job: Path) -> bool:
    """True if eval.py already filled the rubric questionnaire (tg run does this now)."""
    for t in job.iterdir():
        rj = t / "result.json"
        if rj.is_file():
            try:
                if (json.loads(rj.read_text()).get("verifier_result") or {}).get("questionnaire"):
                    return True
            except Exception:
                pass
    return False


def grade(job: Path, model: str) -> None:
    """Fill rubric rewards on the host. Skip if tg run already graded (avoid paying twice)."""
    if _already_graded(job):
        _say("rubric graded", True, f"already graded by tg run ({job.name})")
        return
    r = subprocess.run([PYBIN, str(LIB / "eval.py"), str(job), "--model", model], text=True)
    if r.returncode != 0:
        fail("rubric graded", f"eval.py exited {r.returncode}")
    _say("rubric graded", True, f"eval.py scored {job.name}")


def assert_satisfied(job: Path, min_reward: float) -> None:
    """Every trial's satisfaction reward (filled by eval.py) must clear the threshold."""
    trials = [d for d in job.iterdir() if d.is_dir() and (d / "result.json").exists()]
    if not trials:
        fail("satisfaction >= threshold", f"no trials with result.json in {job.name}")
    worst = 1.0
    for t in trials:
        res = json.loads((t / "result.json").read_text())
        reward = (res.get("verifier_result") or {}).get("rewards", {}).get("reward")
        q = (res.get("verifier_result") or {}).get("questionnaire", {})
        dims = ", ".join(f"{k}={v.get('score')}" for k, v in q.items()) if isinstance(q, dict) else ""
        print(f"    {t.name:<40} reward={reward}  ({dims})")
        if reward is None:
            fail("satisfaction >= threshold", f"{t.name} has no reward (eval.py didn't grade it?)")
        worst = min(worst, reward)
    if worst < min_reward:
        fail("satisfaction >= threshold", f"lowest trial reward {worst} < {min_reward}")
    _say("satisfaction >= threshold", True, f"all {len(trials)} trial(s) >= {min_reward} (lowest {worst})")


def main() -> None:
    ap = argparse.ArgumentParser(description="e2e test of the persona-as-simulated-user -> Copilot CLI pipeline")
    ap.add_argument("--task", default="task/B-Exploration/codebase-qa/requests-html-qa-easy-where-is-xpath-def",
                    help="a rubric-graded template task dir (has instruction.md with {{PERSONA}})")
    ap.add_argument("--persona", default="src/personas/profiles/dev_skeptical_senior.json")
    ap.add_argument("--model", default="claude-opus-4-8", help="eval.py rubric-judge model")
    ap.add_argument("--min-reward", type=float, default=0.5,
                    help="minimum per-trial satisfaction reward to pass (0-1; 0.5 = neutral)")
    ap.add_argument("--dry-run", action="store_true", help="inject only; skip Harbor + eval (no CAPI cost)")
    ap.add_argument("--all-cases", action="store_true",
                    help="run every case in the dataset dir (default: only the injected case)")
    args = ap.parse_args()

    task = (REPO_ROOT / args.task).resolve()
    persona = (REPO_ROOT / args.persona).resolve()

    print("=" * 72)
    print(f"e2e (persona = simulated user): {'DRY-RUN (inject only)' if args.dry_run else 'REAL — drives Copilot CLI, spends CAPI'}")
    print(f"     task       = {args.task}")
    print(f"     persona    = {args.persona}")
    print(f"     min-reward = {args.min_reward}")
    print("=" * 72)

    seed_token_env()
    if not args.dry_run:
        resolve_token()

    category, injected = inject(task, persona)
    if args.dry_run:
        _say("dry-run complete", True, "persona injected; stopped before Harbor")
        return

    # By default run ONLY the injected case (TASK glob), not every sibling in the dataset dir.
    only = "" if args.all_cases else f"*{injected.name}*"
    job = run_harbor(category, only)
    grade(job, args.model)
    assert_satisfied(job, args.min_reward)

    print("=" * 72)
    print("\033[32mE2E PASS\033[0m — persona drove the Copilot CLI and was satisfied above threshold")
    print("=" * 72)


if __name__ == "__main__":
    main()

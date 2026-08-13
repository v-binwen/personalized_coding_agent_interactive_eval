#!/usr/bin/env python3
"""run_e2e.py — run ONE persona-driven case end-to-end and show the data.

The four pieces of a persona-as-a-user run, made explicit and parameterized:

  ① user agent     a persona rendered into the agent's SYSTEM PROMPT (the simulated user)
  ② coding agent   the SUT the user drives — depends on --mode:
                     cli    → Copilot CLI in a terminal      (non-CUA; wired, opus-verified)
                     vscode → Copilot in VS Code, driven via computer-use   (CUA; not yet wired)
  ③ task           a Harbor task the user asks the agent to do
  ④ mode           cli | vscode  — the non-CUA vs CUA switch

For --mode cli this drives src/harbor/run_persona (claude-code plays the persona and
shells out to the real Copilot CLI), then dumps the per-trial reward + satisfaction
questionnaire the grader wrote into result.json.

Usage:
    # any persona from a generated DB into the default task, REAL run on opus-4.8
    python3 src/scripts/run_e2e.py --persona-db persona/persona_data/personas.json --task fizzbuzz-grumpy

    # a specific persona, reproducible
    python3 src/scripts/run_e2e.py --persona-db ... --persona-id persona-00042 --task fizzbuzz-grumpy

    # CUA path (not implemented yet — see src/harbor/ (run_gui.sh + gui-tasks/) for the Computer-1 groundwork)
    python3 src/scripts/run_e2e.py --mode vscode --task ...

This spends a small amount of CAPI tokens (it drives the real Copilot CLI).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]            # .../UserSimulation
VIZ_CASE = REPO_ROOT / "src" / "harbor" / "viz_case.py"
EVAL_PY = REPO_ROOT / "src" / "task-generator" / "_lib" / "eval.py"  # satisfaction grader
JOBS_DIR = REPO_ROOT / "data" / "jobs"
DEFAULT_DATASET = REPO_ROOT / "src" / "harbor" / "persona-uses-copilot"

# opus-4.8 is the project default for the simulated user. Keep the code-agent
# Copilot CLI on auto-routing unless an experiment explicitly pins it.
DEFAULT_MODEL = "claude-opus-4-8"
DEFAULT_COPILOT_MODEL = "auto"
DEFAULT_DB = "persona/persona_data/personas.json"


def show_job_data(job: Path) -> None:
    """Pretty-dump the data a run produced: reward + questionnaire per trial."""
    print("\n" + "=" * 72)
    print(f"DATA from job: {job.name}")
    print("=" * 72)
    trials = [d for d in sorted(job.iterdir()) if d.is_dir() and (d / "result.json").exists()]
    if not trials:
        print("(no trials with result.json)")
        return
    for t in trials:
        res = json.loads((t / "result.json").read_text())
        vr = res.get("verifier_result") or {}
        reward = (vr.get("rewards") or {}).get("reward")
        q = vr.get("questionnaire") or {}
        print(f"\n  trial: {t.name}")
        print(f"  overall reward: {reward}")
        model_path = t / "agent" / "copilot-models.json"
        if model_path.exists():
            try:
                calls = (json.loads(model_path.read_text()).get("calls") or [])
            except Exception:
                calls = []
            chosen = []
            for call in calls:
                model = call.get("chosen_model") if isinstance(call, dict) else None
                if model and model not in chosen:
                    chosen.append(model)
            if chosen:
                print(f"  code-agent chosen model(s): {', '.join(chosen)}")
        if isinstance(q, dict) and q:
            print("  satisfaction questionnaire (per dimension):")
            for dim, cell in q.items():
                score = cell.get("score") if isinstance(cell, dict) else cell
                reason = cell.get("reason", "") if isinstance(cell, dict) else ""
                print(f"    - {dim:<16} {score}/5   {reason}")
        else:
            print("  (no questionnaire — was it graded?)")
        sess = list(t.glob("agent/sessions/projects/*/[!.]*.jsonl"))
        if sess:
            print(f"  transcript: {sess[0]}")
    print("\n" + "=" * 72)


def latest_job(before: set[str]) -> Path | None:
    after = sorted(JOBS_DIR.glob("persona-*"), key=lambda p: p.stat().st_mtime) if JOBS_DIR.exists() else []
    fresh = [p for p in after if p.name not in before]
    return fresh[-1] if fresh else (after[-1] if after else None)


def render_viz(job: Path) -> None:
    """Render the self-contained HTML viewer for the job and print a clickable path.

    run_persona only runs Harbor; the viz/eval post-processing lives in the higher-level
    `tg run` pipeline, so this thin e2e entry renders the viewer itself.
    """
    out = job / "case-viz.html"
    rc = subprocess.run([sys.executable, str(VIZ_CASE), str(job)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    if rc == 0 and out.exists():
        print(f"\n  viz: file://{out}")
    else:
        print(f"\n  (viz render failed for {job.name})")


def run_cli_mode(args) -> int:
    """Non-CUA: persona (system prompt) drives the Copilot CLI via run_persona."""
    env = dict(os.environ)
    env["AGENT"] = "claude-code"
    env["MODEL"] = args.model
    env["COPILOT_MODEL"] = args.copilot_model
    env["WORKERS"] = str(args.workers)
    # ③ task: --task may be a single member name (a glob filter) or a whole dataset dir.
    task = args.task or ""
    if task and (REPO_ROOT / task).is_dir():
        # a dataset dir was passed directly — make it absolute (run_persona cd's away)
        env["TASK_DIR"] = str((REPO_ROOT / task).resolve())
    elif task:
        # a member name within the default dataset — filter to it
        env["PERSONA"] = task
    # ① user agent persona, as a system prompt sourced from a DB. Resolve to an ABSOLUTE
    # path: run_persona cd's to the repo top-level, so a repo-relative db path would miss.
    if args.persona_db:
        db = Path(args.persona_db)
        if not db.is_absolute():
            db = (REPO_ROOT / db) if (REPO_ROOT / db).exists() else db.resolve()
        if not db.exists():
            print(f"ERROR: persona DB not found: {args.persona_db} (resolved {db})", file=sys.stderr)
            return 1
        env["PERSONA_DB"] = str(db)
        if args.persona_id:
            env["PERSONA_ID"] = args.persona_id
        if args.seed is not None:
            env["PERSONA_SEED"] = str(args.seed)

    print(f"+ run_persona  (mode=cli, model={args.model}, task={task or 'ALL'}, "
          f"persona_db={args.persona_db or 'none'}, persona_id={args.persona_id or 'random'})\n")
    env = {**env, "PYTHONPATH": str(REPO_ROOT)}
    return subprocess.run([sys.executable, "-m", "src.scripts.run_persona"],
                          cwd=str(REPO_ROOT.parent), env=env).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["cli", "vscode"], default="cli",
                    help="cli = Copilot CLI (non-CUA); vscode = Copilot in VS Code via computer-use (CUA)")
    ap.add_argument("--task", default="fizzbuzz-grumpy",
                    help="a member name in the default dataset, or a dataset dir under the repo root")
    ap.add_argument("--persona-db", default=DEFAULT_DB, help="persona database JSON (system-prompt source)")
    ap.add_argument("--persona-id", default=None, help="specific persona id; omit to pick any from the DB")
    ap.add_argument("--seed", type=int, default=None, help="make the random persona pick reproducible")
    ap.add_argument("--model", default=DEFAULT_MODEL, help="claude-code model (hyphenated)")
    ap.add_argument("--copilot-model", default=DEFAULT_COPILOT_MODEL, help="model handed to copilot (dotted)")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()

    if args.mode == "vscode":
        print("--mode vscode (CUA) is not wired yet: it needs a VS Code + Copilot GUI task "
              "environment and a computer-use user agent (Computer-1). The groundwork is under "
              "src/harbor/ (run_gui.sh + probe_capi_cua.py). Use --mode cli for now.",
              file=sys.stderr)
        return 2

    before = {p.name for p in JOBS_DIR.glob("persona-*")} if JOBS_DIR.exists() else set()
    rc = run_cli_mode(args)

    job = latest_job(before)
    if job:
        grade_satisfaction(job, args.model)   # ask the simulated user "are you satisfied?"
        show_job_data(job)
        render_viz(job)
        rebuild_index()
    else:
        print("(no job dir found to show data from)")
    return rc


def grade_satisfaction(job: Path, model: str) -> None:
    """THE evaluation: in character as the persona, ask the model whether the user is
    satisfied with what the SUT produced, and write that as the reward + questionnaire.
    This is the project's real eval criterion (not pytest pass/fail). Best-effort."""
    if not EVAL_PY.exists():
        print("  (eval.py not found — skipping satisfaction grading)")
        return
    print("\n===== satisfaction grading (is the simulated user satisfied?) =====")
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    r = subprocess.run([sys.executable, str(EVAL_PY), str(job), "--model", model],
                       cwd=str(REPO_ROOT), env=env)
    if r.returncode != 0:
        print("  (eval.py failed — reward may be the in-harbor pytest score instead)")


def rebuild_index() -> None:
    """Refresh the combined data/viz/index.html so the new batch shows up there too.
    Without this the single-file workspace stays stale and the run looks 'missing'."""
    bi = REPO_ROOT / "src" / "viz" / "build_index.py"
    if not bi.exists():
        return
    r = subprocess.run([sys.executable, str(bi), "--build"],
                       capture_output=True, text=True)
    out = (r.stdout or "").strip().splitlines()
    line = next((l for l in out if l.startswith("[index]")), "")
    print(f"\n  {line or 'rebuilt data/viz/index.html'}")
    print(f"  workspace: file://{(REPO_ROOT / 'data' / 'viz' / 'index.html')}")


if __name__ == "__main__":
    raise SystemExit(main())

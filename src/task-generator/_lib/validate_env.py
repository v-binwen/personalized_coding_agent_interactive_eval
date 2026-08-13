#!/usr/bin/env python3
"""validate_env.py — a SECOND-LEVEL (fast, deterministic) validator for a generated Harbor task,
emitting an actionable fix report so a skill can iterate its environment in a loop.

WHERE THIS SITS — and the deliberate division of labour:

    skill generates a task
        │
        ▼  ┌────────── validation loop (generation time — SECONDS, no docker) ──────────┐
           │  validate_env.py:  structural lint  (+ optional one-pass LLM suggestions)    │
           │      FAIL → emit fix report → the SKILL reads it, edits the task → re-run     │
           └──────────────────────────────────────────────────────────────────────────────┘
        │  (converges to "structurally valid + no obvious quality smell")
        ▼
        FINAL EVAL = src/eval/satisfaction.py. THAT is where we find out whether the Harbor
        environment actually builds & runs, and whether the persona is satisfied. The reward
        comes from there, not here.

By design this tool does NOT build docker or run Harbor. "Does the environment actually come up?"
is intentionally part of the FINAL eval, not the fast loop — it's slow, needs docker, and the
real run already answers it. This validator only catches what can be checked in seconds from the
files on disk: the Harbor structural contract, plus (optionally) one LLM read for quality smells
lint can't see. Passing it does NOT guarantee a good score — it just removes the cheap, certain
failure modes before the expensive real run.

LAYERS:
  lint  (default, ~instant, no network) — Harbor structural contract: required files present,
        task.toml valid, test.sh writes the reward, {{PERSONA}} placeholder kept, environment/src
        present for code tasks, rubric.json valid for deliverable tasks.
  judge (optional, one CAPI call) — quality smells lint can't see (vague / unsolvable-as-written /
        grading doesn't match the ask / persona baked into the task), returned as fix suggestions.

OUTPUT is FOR THE SKILL: per-layer PASS/FAIL with concrete `→ FIX:` instructions (what to change,
where). `--json` emits the machine form for a skill/agen.py to parse and act on.

Usage:
    python3 src/task-generator/_lib/validate_env.py task/<cat>/<sub>/<case>          # lint (default)
    python3 src/task-generator/_lib/validate_env.py task/<cat>/<sub>/<case> --judge  # + LLM suggestions
    python3 src/task-generator/_lib/validate_env.py task/<cat>                       # a whole tree
    python3 src/task-generator/_lib/validate_env.py task/<cat>/<sub>/<case> --json report.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent                    # .../src/task-generator/_lib
REPO_ROOT = LIB.parents[2]                                # .../UserSimulation
TASK_GEN = REPO_ROOT / "src" / "scripts" / "task-gen.py"
TASK_ROOT = REPO_ROOT / "task"
PERSONA_PLACEHOLDER = "{{PERSONA}}"
sys.path.insert(0, str(REPO_ROOT))


# ───────────────────────── helpers ─────────────────────────

def _read(p: Path, limit: int | None = None) -> str:
    try:
        t = p.read_text()
        return t[:limit] if limit else t
    except Exception:
        return ""


def _toml(p: Path) -> dict | None:
    try:
        import tomllib
        return tomllib.loads(p.read_text())
    except Exception:
        return None


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def is_task_dir(d: Path) -> bool:
    return (d / "task.toml").is_file()


def discover_tasks(target: Path) -> list[Path]:
    if is_task_dir(target):
        return [target]
    return sorted({p.parent for p in target.rglob("task.toml") if "_archive" not in p.parts})


def _find_rubric(task: Path) -> Path | None:
    for c in (task / "environment" / "rubric.json", task / "rubric.json", task / "artifacts" / "rubric.json"):
        if c.is_file():
            return c
    return None


def _writes_reward(body: str) -> bool:
    """test.sh writes reward.txt under /logs/verifier — directly or via a path variable
    (the flaky/env-setup families do RESULTS_DIR="/logs/verifier" then $RESULTS_DIR/reward.txt)."""
    if "/logs/verifier/reward.txt" in body:
        return True
    for m in re.finditer(r'(\w+)\s*=\s*"(/logs/verifier[^"]*)"', body):
        if re.search(rf'\$(?:\{{)?{m.group(1)}(?:\}})?/[^"\']*reward\.txt', body):
            return True
    return False


# ───────────────────────── Layer: lint (the default, seconds) ─────────────────────────

def layer_lint(task: Path) -> dict:
    """Deterministic Harbor structural contract. Each failure carries a concrete fix for the skill."""
    fixes: list[str] = []
    notes: list[str] = []

    toml = _toml(task / "task.toml")
    if toml is None:
        fixes.append("task.toml is missing or not valid TOML — regenerate it (gen_task.py writes a valid one).")
    else:
        for k in ("name", "description"):
            if not toml.get(k):
                fixes.append(f"task.toml is missing `{k} = \"...\"` — add it.")
        cmd = (toml.get("verification") or {}).get("command")
        if cmd and "test" not in cmd and not (task / cmd.lstrip("/")).exists():
            notes.append(f"task.toml [verification].command={cmd!r} doesn't resolve to a test entry.")

    if not (task / "environment" / "Dockerfile").is_file():
        fixes.append("environment/Dockerfile is missing. Harbor's build context is environment/, so the "
                     "Dockerfile MUST live there (a root Dockerfile is ignored).")

    test_sh = task / "tests" / "test.sh"
    if not test_sh.is_file():
        fixes.append("tests/test.sh is missing — it is the verifier entry. Add it and make it write "
                     "the reward to /logs/verifier/reward.txt.")
    else:
        body = _read(test_sh)
        if not _writes_reward(body):
            fixes.append("tests/test.sh never writes /logs/verifier/reward.txt (directly or via a "
                         "RESULTS_DIR=\"/logs/verifier\" variable). The harness reads the score from there — "
                         "without it the task always scores blank.")
        if not os.access(test_sh, os.X_OK):
            notes.append("tests/test.sh is not executable — `chmod +x tests/test.sh`.")

    instr = task / "instruction.md"
    if not instr.is_file():
        notes.append("instruction.md is missing (no rendered persona target).")
    elif PERSONA_PLACEHOLDER not in _read(instr) and "__" not in task.name:
        fixes.append(f"instruction.md has no {PERSONA_PLACEHOLDER} placeholder. Task and persona are "
                     f"orthogonal — keep {PERSONA_PLACEHOLDER} where the persona is injected, don't bake a "
                     f"persona into the task body.")

    has_solve = (task / "solution" / "solve.sh").is_file()
    rubric = _find_rubric(task)
    kind = "code" if has_solve else ("rubric" if rubric else "unknown")
    if kind == "unknown":
        fixes.append("Task has neither solution/solve.sh (code task) nor a rubric.json (deliverable task) — "
                     "how is it graded? Add one.")
    if rubric is not None:
        try:
            r = json.loads(rubric.read_text())
            if not (isinstance(r, list) and r and all("key" in q and "question" in q for q in r)):
                fixes.append(f"{rubric.name} must be a non-empty JSON list of {{\"key\":..., \"question\":...}}.")
        except Exception:
            fixes.append(f"{rubric.name} is not valid JSON — fix the syntax.")
    if kind == "code" and not (task / "environment" / "src").is_dir():
        fixes.append("Code task has no environment/src/. The Dockerfile copies environment/ into the "
                     "container, so the source under test MUST be written to environment/src/ (the classic "
                     "assembler trap — gen_task.py writes both environment/src/ and a root src/ copy).")

    return {"layer": "lint", "passed": not fixes, "kind": kind, "fixes": fixes, "notes": notes}


# ───────────────────────── Layer: judge (optional, one CAPI call) ─────────────────────────

JUDGE_SYS = (
    "You are reviewing ONE auto-generated Harbor coding-benchmark task for a skill that will EDIT "
    "it to fix problems. You see the agent instruction, the grading (test.sh/rubric), and the "
    "reference solution if any. Do NOT solve it. Identify concrete quality problems a skill should "
    "fix — vagueness, unsolvable-as-specified, grading that doesn't measure the asked-for work or "
    "that a correct solution could still fail, a persona baked into the task. Respond with STRICT "
    "JSON: {\"ok\": true|false, \"fixes\": [\"<actionable instruction>\", ...], "
    "\"scores\": {\"solvable\":1-5,\"clarity\":1-5,\"grading_sound\":1-5,\"persona_orthogonal\":1-5}}."
)


def call_capi(system: str, user: str, model: str) -> str:
    import requests
    if not (os.environ.get("CC_GITHUB_COPILOT_TOKEN") or os.environ.get("GITHUB_COPILOT_TOKEN") or os.environ.get("CC_ADK_ENV")):
        try:
            _load_module(TASK_GEN, "_taskgen").ensure_adk_env()
        except Exception:
            pass
    from src.config import CAPI_BASE_URL, copilot_token
    r = requests.post(f"{CAPI_BASE_URL}/v1/messages",
                      headers={"Authorization": f"Bearer {copilot_token()}",
                               "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": model, "max_tokens": 700, "system": system,
                            "messages": [{"role": "user", "content": user}]}, timeout=120)
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")


def layer_judge(task: Path, model: str) -> dict:
    instr = _read(task / "instruction.md", 4000) or _read(task / "environment" / "task.txt", 4000)
    test = _read(task / "tests" / "test.sh", 2500)
    test_code = _read(task / "tests" / "test_code.py", 3000)
    rp = _find_rubric(task)
    rubric = _read(rp, 1500) if rp else "(none — graded by test only)"
    solve = _read(task / "solution" / "solve.sh", 2500) or "(none — rubric-graded, no reference solution)"
    user = (f"INSTRUCTION:\n{instr or '(missing)'}\n\nGRADING test.sh:\n{test or '(missing)'}\n\n"
            f"GRADING test_code.py:\n{test_code or '(none)'}\n\nGRADING rubric.json:\n{rubric}\n\n"
            f"REFERENCE solution/solve.sh:\n{solve}\n\nReturn the strict JSON described.")
    try:
        text = call_capi(JUDGE_SYS, user, model)
    except Exception as e:
        return {"layer": "judge", "passed": None, "ran": False,
                "notes": [f"judge skipped — CAPI call failed: {type(e).__name__}: {e}"]}
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {"layer": "judge", "passed": None, "ran": True, "fixes": [], "notes": ["(judge returned no JSON)"]}
    try:
        d = json.loads(m.group(0))
    except Exception:
        return {"layer": "judge", "passed": None, "ran": True, "fixes": [], "notes": ["(judge JSON unparseable)"]}
    scores = d.get("scores", {}) or {}
    fixes = [str(f) for f in (d.get("fixes") or [])]
    weak = [k for k, v in scores.items() if isinstance(v, (int, float)) and v <= 2]
    passed = bool(d.get("ok", not fixes)) and not weak
    return {"layer": "judge", "passed": passed, "ran": True, "scores": scores,
            "weak_dimensions": weak, "fixes": fixes}


# ───────────────────────── orchestration ─────────────────────────

def validate(task: Path, *, do_judge: bool, model: str) -> dict:
    rel = str(task.relative_to(REPO_ROOT)) if task.is_relative_to(REPO_ROOT) else str(task)
    layers = [layer_lint(task)]
    if do_judge:
        layers.append(layer_judge(task, model))
    hard_fail = any(l.get("passed") is False for l in layers)
    return {"task": rel, "name": task.name, "passed": not hard_fail, "layers": layers}


_MARK = {True: "PASS", False: "FAIL", None: "skip"}


def print_report(results: list[dict]) -> None:
    for r in results:
        print(f"\n{'='*70}\n{'PASS' if r['passed'] else 'FAIL'}  {r['task']}")
        for l in r["layers"]:
            print(f"  [{_MARK[l.get('passed')]}] {l['layer']}"
                  + (f"  (kind={l['kind']})" if l.get("kind") else "")
                  + (f"  scores={l['scores']}" if l.get("scores") else ""))
            for fix in l.get("fixes", []):
                print(f"      → FIX: {fix}")
            for n in l.get("notes", []):
                print(f"      · {n}")
    n_pass = sum(r["passed"] for r in results)
    print(f"\n{'='*70}\nSUMMARY: {n_pass}/{len(results)} task(s) pass validation.")
    if n_pass < len(results):
        print("Skills: read each → FIX above, edit the task in place, re-run validate_env.py until PASS.")
    print("Reminder: validation is the fast pre-filter, NOT the final eval. Whether the Harbor "
          "environment truly comes up — and the actual score — is decided by src/eval/satisfaction.py "
          "(persona runs the Copilot CLI, then rates satisfaction).")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="fast (seconds) validation of a generated Harbor task; emits a fix report for the skill loop")
    ap.add_argument("target", help="a task dir, or a tree of tasks")
    ap.add_argument("--judge", action="store_true", help="also run the one-pass LLM quality-suggestion layer (CAPI)")
    ap.add_argument("--model", default="claude-haiku-4-5", help="CAPI judge model (with --judge)")
    ap.add_argument("--json", metavar="PATH", help="also write the full report as JSON (for skills/agen.py to parse)")
    args = ap.parse_args()

    target = Path(args.target)
    if not target.is_absolute():
        target = (REPO_ROOT / target).resolve()
    if not target.exists():
        sys.exit(f"not found: {target}")
    tasks = discover_tasks(target)
    if not tasks:
        sys.exit(f"no task.toml under {target}")

    results = [validate(t, do_judge=args.judge, model=args.model) for t in tasks]
    print_report(results)
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1))
        print(f"\nwrote {args.json}")
    sys.exit(1 if any(not r["passed"] for r in results) else 0)


if __name__ == "__main__":
    main()

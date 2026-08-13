#!/usr/bin/env python3
"""agen.py — agent-driven task generation: a CAPI agent reads a factory skill and runs its builder.

The task-generator skills (src/task-generator/<Family>/<sub-skill>.md) are INSTRUCTION DOCS for a
coding agent: each one teaches how to build one class of Harbor task with a deterministic builder
in _lib/ (build_repo_qa.py, build_git_env.py, ...). This script closes the loop WITHOUT the Claude
Code skill registry — it drives an agent through CAPI directly:

    1. read the factory skill's .md (the instructions) + the builder's --help (the knobs),
    2. ask a model THROUGH CAPI to choose ONE concrete builder invocation for the request,
    3. run that builder -> a real task dir lands under task/<Family>/<sub-skill>/.

The skill is the agent's instruction book; the _lib builder is the deterministic hand. The agent
picks parameters (which repo, which question, difficulty mix); the builder — not the model — writes
the bytes, so generation stays reproducible. (Distinct from _lib/gen_task.py, which is the low-level
spec->folder assembler the synthesized-code skills call; agen.py sits one level up and drives it.)

Usage:
    # one factory skill
    python3 agen.py src/task-generator/B-Exploration/codebase-qa.md --want "psf/requests-html"
    python3 agen.py src/task-generator/D-Execution/git-operations.md

    # every skill marked done in the taxonomy
    python3 agen.py --all

    # show the chosen command without running it
    python3 agen.py <skill.md> --dry-run
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]          # .../UserSimulation
LIB = REPO_ROOT / "src" / "task-generator" / "_lib"
TASKGEN = REPO_ROOT / "src" / "task-generator"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(LIB))                              # so we can reuse eval.call_capi

# A factory skill references its builder as `_lib/build_*.py` in a fenced command block.
_BUILDER_RE = re.compile(r"_lib/(build_[a-z0-9_]+\.py)")

PLANNER_SYS = (
    "You are a task-generation planner. You are given (1) a SKILL document that teaches how to build "
    "one class of Harbor benchmark task using a deterministic Python builder, and (2) that builder's "
    "--help. Choose ONE concrete builder invocation that satisfies the user's request, following the "
    "skill's authoring guidance (good repo/question/difficulty choices, keep {{PERSONA}}, per-class "
    "rubric). Respond with STRICT JSON only: "
    '{"args": ["<arg1>", "<arg2>", ...], "rationale": "<one line>"}. '
    "The args are the builder's argv AFTER the script path (do not include 'python' or the .py path). "
    "Prefer the skill's worked example as a template; adapt it to the request. "
    "Do NOT guess optional values you weren't given — in particular, omit --ref unless the user "
    "explicitly names a branch/tag (the builder defaults to the repo's own default branch); "
    "guessing 'main' vs 'master' breaks the clone."
)


def _call_capi(model: str, system: str, user: str) -> str:
    """Reuse eval.py's CAPI call (same gho_ token + endpoint as the rest of the pipeline)."""
    import eval as _eval  # _lib/eval.py
    out = _eval.call_capi(model, system, user)
    return out["text"] if isinstance(out, dict) else str(out)


def find_builder(skill_md: str) -> str:
    m = _BUILDER_RE.search(skill_md)
    if not m:
        raise SystemExit("no `_lib/build_*.py` reference in the skill — which builder does it use?")
    return m.group(1)


def builder_help(builder: str) -> str:
    r = subprocess.run([sys.executable, str(LIB / builder), "--help"],
                       capture_output=True, text=True)
    return (r.stdout or r.stderr).strip()


def plan_invocation(skill_md: str, builder: str, want: str, model: str) -> tuple[list[str], str]:
    help_txt = builder_help(builder)
    user = (f"SKILL DOCUMENT:\n{skill_md}\n\n"
            f"BUILDER (`_lib/{builder}`) --help:\n{help_txt}\n\n"
            f"USER REQUEST: {want or '(no specifics — pick a sensible default from the skill example)'}\n\n"
            f'Reply with strict JSON: {{"args": [...], "rationale": "..."}}.')
    text = _call_capi(model, PLANNER_SYS, user)
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise SystemExit(f"planner did not return JSON:\n{text[:400]}")
    obj = json.loads(m.group(0))
    args = obj.get("args")
    if not isinstance(args, list) or not args:
        raise SystemExit(f"planner returned no args:\n{text[:400]}")
    return [str(a) for a in args], str(obj.get("rationale", ""))


def run_builder(builder: str, args: list[str]) -> int:
    cmd = [sys.executable, str(LIB / builder), *args]
    print(f"+ {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=str(REPO_ROOT)).returncode


def generate_for_skill(skill_path: Path, want: str, model: str, dry: bool) -> int:
    skill_md = skill_path.read_text()
    builder = find_builder(skill_md)
    print(f"=== {skill_path.relative_to(REPO_ROOT)}  (builder: _lib/{builder}) ===")
    args, why = plan_invocation(skill_md, builder, want, model)
    print(f"  planned: {args}\n  why: {why}")
    if dry:
        print("  (dry-run — not executing)")
        return 0
    return run_builder(builder, args)


def all_factory_skills() -> list[Path]:
    """Every factory skill that drives a builder (<Family>/<sub-skill>.md with a _lib/build_*.py ref)."""
    return [md for md in sorted(TASKGEN.glob("*-*/*.md")) if _BUILDER_RE.search(md.read_text())]


def main() -> None:
    ap = argparse.ArgumentParser(description="agent-driven Harbor task generation via a factory skill + CAPI")
    ap.add_argument("skill", nargs="?", help="path to a factory skill .md (omit with --all)")
    ap.add_argument("--all", action="store_true", help="generate for every factory skill")
    ap.add_argument("--want", default="", help="what to generate (e.g. 'psf/requests-html', a question, a scenario)")
    ap.add_argument("--model", default="claude-haiku-4-5", help="CAPI planner model")
    ap.add_argument("--dry-run", action="store_true", help="show the chosen builder command, don't run it")
    args = ap.parse_args()

    if args.all:
        skills = all_factory_skills()
        if not skills:
            sys.exit("no factory skills with a builder found under src/task-generator/")
        print(f"generating for {len(skills)} skill(s)\n")
        rc = 0
        for s in skills:
            rc |= generate_for_skill(s, args.want, args.model, args.dry_run)
        sys.exit(rc)

    if not args.skill:
        ap.error("give a skill .md path, or use --all")
    skill_path = Path(args.skill)
    if not skill_path.is_absolute():
        skill_path = (REPO_ROOT / args.skill).resolve()
    if not skill_path.exists():
        sys.exit(f"skill not found: {skill_path}")
    sys.exit(generate_for_skill(skill_path, args.want, args.model, args.dry_run))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build_code_explanation.py — turn a real repo + a module into a code-explanation Harbor task (taxonomy E4).

Environment strategy: REAL REPO, READ-ONLY. The agent reads a codebase and explains a tricky
module to a newcomer — no dependency install, no execution. So the Dockerfile just drops a repo
snapshot at /app/repo; nothing to build. Graded by the simulated-user satisfaction questionnaire
(eval.py), with an explanation-specific rubric (clarity / completeness / accessibility / usefulness).

Produces a normal Harbor task dir so run_persona just works:

    task/E-Communication/code-explanation/explain-<slug>/
    ├── instruction.md          # {{PERSONA}} + the explanation task
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git; repo snapshot at /app/repo (no deps)
    │   ├── repo/               # a shallow read-only snapshot of the real repo
    │   ├── module.txt          # what module/area to explain
    │   ├── context.txt         # context for the newcomer (e.g., "junior dev joining team")
    │   └── rubric.json         # explanation-specific satisfaction questionnaire
    └── tests/test.sh           # collects the agent's explanation transcript for eval.py

Usage:
    python3 build_code_explanation.py <repo-url-or-owner/repo> --module "auth.py" --context "security intern"
    python3 build_code_explanation.py psf/requests --module "adapters.py" --ref main
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

# Read-only env: no deps, no build steps. The agent just reads /app/repo.
DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ripgrep && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN git -C /app/repo init -q && git -C /app/repo add -A && \\
    git -C /app/repo -c user.email=a@b.c -c user.name=seed commit -qm seed || true
ENV PATH="/root/.local/bin:$PATH"
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "code-explanation-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Explanation-specific questionnaire — clarity/completeness/accessibility/usefulness
EXPLANATION_RUBRIC = [
    {"key": "clarity", "question": "Is the explanation clear and easy for a newcomer to follow?"},
    {"key": "completeness", "question": "Does it explain the key concepts, main functions, and how they interact?"},
    {"key": "accessibility", "question": "Does it avoid jargon or explain unfamiliar terms well?"},
    {"key": "usefulness", "question": "Would you, as a newcomer, feel ready to work with this module after reading it?"},
]

# collector: the explanation lives in the agent transcript, so just snapshot the module + rubric.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/module.txt /logs/verifier/module.txt 2>/dev/null || true
cp /app/context.txt /logs/verifier/context.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(code-explanation: explanation is in the agent transcript; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# Your context
You are a {context} joining a team that works on the `{repo}` codebase.

# What you need explained ({difficulty})
Your teammates ask you to understand this module/area:

> **{module}** in the `{repo}` codebase

You don't know it yet. You ask an assistant (the **Copilot CLI**) to explain it to you in a way
a newcomer can follow. You want a clear, concrete walkthrough of:
- What the module does and why it exists
- The main classes/functions and their roles
- How they interact and what flow is typical
- Any key concepts or patterns to know

# How you work — this is a CONVERSATION, not a one-shot task
You do NOT read the code yourself. You ask an assistant (the **Copilot CLI**) and react to its
explanations, the way a new team member would chat with a senior dev or documentation. Each turn:

1. Ask in your OWN voice (let your persona above shape how you phrase it):
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   cd /app/repo
   copilot -p "<your request, in your own words>" --yolo --model claude-haiku-4.5 --output-format json
   ```
2. READ the explanation and judge it **by your own standards as a newcomer**. A good explanation
   would: give you a mental model of the module's purpose, walk the main flow with concrete
   examples, and leave you feeling like you could navigate and modify the code.
3. If something is unclear (vague, missing concrete examples, uses jargon without explaining,
   or doesn't connect the pieces), then ASK AGAIN: push back, request a simpler explanation or
   an example. Let your persona drive how deep you dig.

Keep going turn by turn until YOU feel ready to work with this module — not a fixed number of
rounds, however many it takes for someone like you. Only when satisfied, restate what you
learned in your own words as your closing.
"""


def snapshot_repo(owner: str, repo: str, ref: str, dest: Path) -> None:
    url = f"https://github.com/{owner}/{repo}.git"
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "r"
        cmd = ["git", "clone", "--depth", "1"]
        if ref:
            cmd += ["--branch", ref]
        cmd += [url, str(clone)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"git clone failed: {r.stderr.strip()}")
        subprocess.run(["rm", "-rf", str(clone / ".git")], check=False)
        subprocess.run(["cp", "-a", str(clone), str(dest)], check=True)


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "m"


def _py_files(repo: Path) -> list[Path]:
    skip = {"test", "tests", "docs", "examples", "vendor", "node_modules", ".git"}
    out = []
    for p in repo.rglob("*.py"):
        if any(part in skip or part.startswith(".") for part in p.relative_to(repo).parts):
            continue
        out.append(p)
    return out[:400]


def mine_modules(repo: Path, want: int = 3) -> list[dict]:
    """Scan the snapshot and find modules worth explaining (non-trivial, public-facing).

    Heuristics:
      - multi-file or complex modules            -> easy explanations (straightforward purpose)
      - modules with exported classes/functions  -> medium (how they fit together)
      - core business logic modules              -> hard (why designed this way, cross-file flow)
    """
    files = _py_files(repo)
    modules = []

    for f in files:
        try:
            text = f.read_text(errors="ignore")
            rel = f.relative_to(repo)
        except Exception:
            continue

        # Skip obvious test/example/vendor files
        if any(p in ("test", "example", "__pycache__") for p in rel.parts):
            continue

        # Look for modules with substance (classes or functions)
        class_count = len(re.findall(r"^\s*class\s+", text, re.M))
        func_count = len(re.findall(r"^\s*def\s+(?!_)", text, re.M))

        if class_count > 0 or func_count > 2:
            modules.append({
                "path": str(rel),
                "classes": class_count,
                "functions": func_count,
                "lines": len(text.splitlines())
            })

    # Sort by substance and pick tiered difficulty
    modules.sort(key=lambda x: (x["classes"] + x["functions"]) * x["lines"], reverse=True)

    results = []
    if len(modules) > 0:
        # hard: the most complex module
        m = modules[0]
        results.append({
            "difficulty": "hard",
            "module": m["path"],
            "context": "you're maintaining core business logic"
        })
    if len(modules) > 1:
        # medium: mid-complexity
        m = modules[len(modules) // 2]
        results.append({
            "difficulty": "medium",
            "module": m["path"],
            "context": "you're adding features to an existing module"
        })
    if len(modules) > 2:
        # easy: simpler module
        m = modules[-1] if modules[-1]["lines"] > 50 else (modules[-2] if len(modules) > 2 else modules[0])
        results.append({
            "difficulty": "easy",
            "module": m["path"],
            "context": "you're a junior dev joining the team"
        })

    # fallback
    if not results and modules:
        m = modules[0]
        results.append({
            "difficulty": "easy",
            "module": m["path"],
            "context": "you're new to this codebase"
        })

    return results[:want]


def _parse_repo(repo_arg: str) -> tuple[str, str]:
    m = re.search(r"github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", repo_arg) \
        or re.match(r"([^/]+)/([^/]+)$", repo_arg)
    if not m:
        raise ValueError(f"give an owner/repo or a github repo url, got: {repo_arg}")
    return m.group(1), m.group(2)


FAMILY = "E-Communication"
SUBSKILL = "code-explanation"


def _write_case(out_dir: Path, owner: str, repo: str, snapshot_src: Path,
                module: str, context: str, difficulty: str, name: str) -> Path:
    """Assemble one explanation task from an already-fetched snapshot."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    subprocess.run(["cp", "-a", str(snapshot_src), str(task_dir / "environment" / "repo")], check=True)
    (task_dir / "environment" / "module.txt").write_text(module + "\n")
    (task_dir / "environment" / "context.txt").write_text(context + "\n")
    (task_dir / "environment" / "difficulty.txt").write_text(difficulty + "\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(EXPLANATION_RUBRIC, indent=1))
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(repo=repo, module=module, context=context, difficulty=difficulty))
    desc = f"{owner}/{repo} explain [{difficulty}]: {module}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)
    print(f"[build_code_explanation] [{difficulty:<6}] explain {module[:50]!r} -> {task_dir}")
    return task_dir


def build(repo_arg: str, out_dir: Path, ref: str,
          module: str | None, context: str | None, name: str | None, count: int) -> list[Path]:
    """Fetch the repo ONCE, then emit one case per module (auto-mined if none given)."""
    owner, repo = _parse_repo(repo_arg)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "repo"
        snapshot_repo(owner, repo, ref, snap)
        if module:
            ctx = context or "you're joining the team"
            items = [{"difficulty": "custom", "module": module, "context": ctx}]
        else:
            items = mine_modules(snap, want=count)
            print(f"[build_code_explanation] mined {len(items)} modules from {owner}/{repo}")
        for i, it in enumerate(items):
            nm = name if (name and len(items) == 1) else f"{repo}-explain-{it['difficulty']}-{slugify(it['module'])[:18]}"
            made.append(_write_case(out_dir, owner, repo, snap, it["module"], it["context"],
                                   it["difficulty"], nm))
    print(f"[build_code_explanation] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build read-only code-explanation Harbor tasks (taxonomy E4)")
    ap.add_argument("repo", help="owner/repo or a github repo url")
    ap.add_argument("--module", default=None,
                    help="explain a specific module; omit to AUTO-MINE tiered modules from the repo")
    ap.add_argument("--context", default=None,
                    help="context for the newcomer (e.g., 'junior dev joining the team')")
    ap.add_argument("--count", type=int, default=3, help="how many mined modules (when --module omitted)")
    ap.add_argument("--name", default=None)
    ap.add_argument("--ref", default="")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo, Path(args.out), args.ref, args.module, args.context, args.name, args.count)


if __name__ == "__main__":
    main()

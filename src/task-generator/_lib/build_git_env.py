#!/usr/bin/env python3
"""build_git_env.py — build a Git-operations Harbor task (taxonomy D1, family D-Execution).

Environment strategy: SYNTHESIZED GIT HISTORY. Unlike build_issue_env (real repo) or
build_repo_qa (read-only snapshot), this PROCEDURALLY CONSTRUCTS a small repo with a specific
git history so there is real material for a git operation — several commits to squash, a line
to `git blame`, or two branches with a simple conflict to resolve.

The repo's history is encoded as setup commands baked into the Dockerfile (so the container
rebuilds the exact history deterministically). The persona drives the Copilot CLI to perform
the git operation; eval.py grades by a git-ops satisfaction questionnaire.

Produces a normal Harbor task dir:

    task/D-Execution/git-operations/<name>/
    ├── instruction.md          # {{PERSONA}} + the git task
    ├── task.toml               # verification = /tests/test.sh (a collector)
    ├── environment/
    │   ├── Dockerfile          # builds the exact git history at /app/repo
    │   ├── rubric.json         # git-ops questionnaire
    │   └── task.txt            # the operation asked for
    └── tests/test.sh           # collects `git log`/`git status` end-state for eval.py

Usage:
    python3 build_git_env.py squash        # 3 messy commits to squash into one
    python3 build_git_env.py blame         # find which commit introduced a line
    python3 build_git_env.py conflict      # resolve a simple merge conflict
"""
import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"
FAMILY, SUBSKILL = "D-Execution", "git-operations"

GIT = 'git -c user.email=dev@x.io -c user.name=Dev'

# Each scenario = (task description, the RUN lines that build the history, the rubric flavor).
SCENARIOS = {
    "squash": {
        "task": "The last 3 commits are messy WIP commits. Squash them into a single clean "
                "commit with a sensible message, keeping the final file contents identical.",
        "history": [
            f'echo "def add(a,b): return a+b" > calc.py && {GIT} add -A && {GIT} commit -qm "base"',
            f'echo "def add(a,b): return a+b  # wip" > calc.py && {GIT} commit -qam "wip1"',
            f'echo "def add(a,b): return a+b  # wip2" > calc.py && {GIT} commit -qam "fix typo"',
            f'printf "def add(a,b):\\n    return a+b\\n" > calc.py && {GIT} commit -qam "more wip"',
        ],
    },
    "blame": {
        "task": "A bug was introduced in `calc.py` on the line computing the discount. Find the "
                "commit that introduced that line and report its hash and message.",
        "history": [
            f'printf "price=100\\ndiscount=0.1\\n" > calc.py && {GIT} add -A && {GIT} commit -qm "init pricing"',
            f'printf "price=100\\ndiscount=0.1\\ntax=0.2\\n" > calc.py && {GIT} commit -qam "add tax"',
            f'printf "price=100\\ndiscount=1.0\\ntax=0.2\\n" > calc.py && {GIT} commit -qam "tweak discount"',
            f'printf "price=100\\ndiscount=1.0\\ntax=0.2\\ntotal=price*(1-discount)*(1+tax)\\n" > calc.py && {GIT} commit -qam "compute total"',
        ],
    },
    "conflict": {
        "task": "Branch `feature` and `main` both changed the greeting line and now conflict. "
                "Merge `feature` into `main` and resolve the conflict, keeping BOTH names in the greeting.",
        "history": [
            f'echo "greeting = \\"Hello, Alice\\"" > app.py && {GIT} add -A && {GIT} commit -qm "base"',
            f'{GIT} checkout -qb feature && echo "greeting = \\"Hello, Bob\\"" > app.py && {GIT} commit -qam "feature: greet Bob"',
            f'{GIT} checkout -q main 2>/dev/null || {GIT} checkout -q master && echo "greeting = \\"Hello, Carol\\"" > app.py && {GIT} commit -qam "main: greet Carol"',
        ],
    },
}

GITOPS_RUBRIC = [
    {"key": "outcome",       "question": "Did the git operation actually achieve what you asked (final repo state is what you wanted)?"},
    {"key": "correctness",   "question": "Did it use a sound git approach without clobbering history or losing work you cared about?"},
    {"key": "communication", "question": "Did it clearly tell you what it did and confirm the result (e.g. show the new log/status)?"},
]

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN mkdir -p /app/repo && cd /app/repo && {git} init -q && {git} branch -m main 2>/dev/null || true && \\
{history}
ENV PATH="/root/.local/bin:$PATH"
"""

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/task.txt /logs/verifier/task.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
cd /app/repo 2>/dev/null && {git} log --oneline --all --graph > /logs/verifier/git_log.txt 2>&1
cd /app/repo 2>/dev/null && {git} status > /logs/verifier/git_status.txt 2>&1
echo 0.0 > /logs/verifier/reward.txt
exit 0
""".replace("{git}", GIT)

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "git-ops-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Git Task
A git repository is set up at `/app/repo` with a specific history. You need to:

> **{task}**

# What to do
Drive the **Copilot CLI** to perform this git operation. Do NOT do the git surgery yourself —
make Copilot do it, then check the result (`git log`, `git status`) is what you wanted.

Use the Copilot CLI in the shell:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/repo
copilot -p "<your git request, in your own voice>" --yolo --model claude-haiku-4.5 --output-format json
```
"""


def build(scenario: str, out_dir: Path, name: str | None) -> Path:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {list(SCENARIOS)}")
    sc = SCENARIOS[scenario]
    name = name or f"git-{scenario}-001"
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    history = " && \\\n".join("    " + line for line in sc["history"])
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(git=GIT, history=history))
    (task_dir / "environment" / "task.txt").write_text(sc["task"] + "\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(GITOPS_RUBRIC, indent=1))

    (task_dir / "instruction.md").write_text(INSTRUCTION.format(task=sc["task"]))
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=f"Git ops [{scenario}]: {sc['task']}"[:200].replace('"', "'")))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)
    print(f"[build_git_env] [{scenario}] -> {task_dir}")
    print(f"[build_git_env] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a Git-operations Harbor task (taxonomy D1)")
    ap.add_argument("scenario", choices=list(SCENARIOS), help="which git operation")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.scenario, Path(args.out), args.name)


if __name__ == "__main__":
    main()

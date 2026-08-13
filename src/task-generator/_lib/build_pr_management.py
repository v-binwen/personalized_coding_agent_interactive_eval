#!/usr/bin/env python3
"""build_pr_management.py — build a PR-management Harbor task (taxonomy D4, family D-Execution).

Environment strategy: SYNTHESIZED GIT REPO + SIMULATED GITHUB FEEDBACK. Unlike build_git_env
(git history surgery), this creates a small repo with a working main branch and simulates
a GitHub PR workflow — the persona creates a branch, makes changes, and applies review feedback
from a pre-written feedback file (simulating GitHub PR comments).

The repo and feedback are encoded as setup commands/files baked into the Dockerfile so the
container rebuilds deterministically. The persona drives the Copilot CLI to perform the PR
management workflow; eval.py grades by a PR-management satisfaction questionnaire.

Produces a normal Harbor task dir:

    task/D-Execution/branch-pr-management/<name>/
    ├── instruction.md          # {{PERSONA}} + the PR task
    ├── task.toml               # verification = /tests/test.sh (a collector)
    ├── environment/
    │   ├── Dockerfile          # builds the repo + feedback at /app
    │   ├── rubric.json         # PR-management questionnaire
    │   └── task.txt            # the operation asked for
    └── tests/test.sh           # collects repo state + feedback for eval.py

Usage:
    python3 build_pr_management.py create-branch    # create a feature branch and commit
    python3 build_pr_management.py apply-feedback   # create a branch, then apply PR feedback
    python3 build_pr_management.py rebase-and-push  # rebase a branch and prepare to push
"""
import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"
FAMILY, SUBSKILL = "D-Execution", "branch-pr-management"

GIT = 'git -c user.email=dev@x.io -c user.name=Dev'

# Each scenario = (task description, repo setup, changes to make, optional feedback, rubric flavor).
SCENARIOS = {
    "create-branch": {
        "task": "Create a feature branch named 'add-auth-handler' from main, make a small change "
                "(add a comment to app.py), and commit it. Show the branch and commit log.",
        "repo_setup": [
            f'echo "# Simple app" > app.py && {GIT} add -A && {GIT} commit -qm "init app"',
            f'echo "# Config" > config.py && {GIT} add -A && {GIT} commit -qm "add config"',
        ],
        "feedback": None,
    },
    "apply-feedback": {
        "task": "Create a feature branch 'fix-logging', read the feedback in /app/feedback.txt "
                "(simulating PR comments), make the requested changes, and commit them. "
                "Show the final diff.",
        "repo_setup": [
            f'printf "import logging\\nlogger = logging.getLogger(__name__)\\n# TODO: add formatter\\n" > app.py && {GIT} add -A && {GIT} commit -qm "init logging"',
        ],
        "feedback": """# PR Feedback for fix-logging

## Comment 1: Missing logger configuration
- File: app.py
- Issue: The logger is created but never configured with a handler or formatter
- Requested Change: Add a StreamHandler and a basicConfig call

## Comment 2: No docstring
- Issue: The module lacks a docstring explaining its purpose
- Requested Change: Add a module-level docstring at the top of app.py
""",
    },
    "rebase-and-push": {
        "task": "Main has a new commit. Create a 'feature-xyz' branch, make a commit there, "
                "then rebase it onto the updated main. Show the rebased history.",
        "repo_setup": [
            f'echo "version = 1.0" > version.txt && {GIT} add -A && {GIT} commit -qm "init version"',
            f'{GIT} checkout -qb feature-xyz',
            f'echo "# my feature" > feature.py && {GIT} add -A && {GIT} commit -qm "add feature"',
            f'{GIT} checkout -q main',
            f'echo "version = 1.1" > version.txt && {GIT} commit -qam "bump version on main"',
        ],
        "feedback": None,
    },
}

PR_MGMT_RUBRIC = [
    {"key": "branch_hygiene", "question": "Did it create a sensible, well-named branch and keep the history clean?"},
    {"key": "feedback_application", "question": "Did it correctly apply any review feedback or requested changes?"},
    {"key": "pr_readiness", "question": "Is the final state ready for a PR (clean commits, good messages, no conflicts)?"},
    {"key": "communication", "question": "Did it clearly show what it did (branch name, commits, diff)?"},
]

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN mkdir -p /app && cd /app && {git} init -q && {git} branch -m main 2>/dev/null || true && \\
{history}
ENV PATH="/root/.local/bin:$PATH"
"""

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/task.txt /logs/verifier/task.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
cd /app 2>/dev/null && {git} branch -a > /logs/verifier/branches.txt 2>&1
cd /app 2>/dev/null && {git} log --oneline --all --graph > /logs/verifier/git_log.txt 2>&1
cd /app 2>/dev/null && {git} status > /logs/verifier/git_status.txt 2>&1
cd /app 2>/dev/null && {git} diff main > /logs/verifier/diff.txt 2>&1 || true
echo 0.0 > /logs/verifier/reward.txt
exit 0
""".replace("{git}", GIT)

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "pr-mgmt-env"

[env]
GIT_REPO = "/app"

[verification]
command = "/tests/test.sh"
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your PR Management Task
A git repository is set up at `/app` with a working main branch. You need to:

> **{task}**

# What to do
Drive the **Copilot CLI** to perform this PR management operation. Do NOT do the git work yourself —
make Copilot do it, then verify the result (check `git branch`, `git log`, `git status`).

Use the Copilot CLI in the shell:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app
copilot -p "<your PR task, in your own voice>" --yolo --model claude-haiku-4.5 --output-format json
```

If there is a `/app/feedback.txt` file, read it first (it simulates PR review comments) and incorporate those changes.
"""

FEEDBACK_NOTE = """
(Note: If feedback.txt exists in the environment, the persona should read it and incorporate those changes.)
"""


def build(scenario: str, out_dir: Path, name: str | None) -> Path:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {list(SCENARIOS)}")
    sc = SCENARIOS[scenario]
    name = name or f"pr-{scenario}-001"
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Build repo history
    history = " && \\\n".join("    " + line for line in sc["repo_setup"])
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(git=GIT, history=history))

    # Write task description
    (task_dir / "environment" / "task.txt").write_text(sc["task"] + "\n")

    # Write rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(PR_MGMT_RUBRIC, indent=1))

    # If feedback exists, write it to the environment
    if sc["feedback"]:
        (task_dir / "environment" / "feedback.txt").write_text(sc["feedback"])

    # Write instruction
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(task=sc["task"]))

    # Write task.toml
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=f"PR management [{scenario}]: {sc['task']}"[:200].replace('"', "'")))

    # Write collector script
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_pr_management] [{scenario}] -> {task_dir}")
    print(f"[build_pr_management] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a PR-management Harbor task (taxonomy D4)")
    ap.add_argument("scenario", choices=list(SCENARIOS), help="which PR management operation")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.scenario, Path(args.out), args.name)


if __name__ == "__main__":
    main()

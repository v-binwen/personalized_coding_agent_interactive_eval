#!/usr/bin/env python3
"""build_pr_description.py — build a PR-description Harbor task (taxonomy E1, family E-Communication).

Environment strategy: REAL GIT REPO + REALISTIC DIFFS. The persona reads a committed diff
and writes a PR description for it. We create a real git repo with main and a feature branch
containing realistic code changes; the persona's task is to write a clear, professional PR
description summarizing those changes.

The repo and branches are encoded as setup commands baked into the Dockerfile so the
container rebuilds deterministically. The persona drives the Copilot CLI to write/refine
a PR description; eval.py grades by a PR-description satisfaction questionnaire.

Produces a normal Harbor task dir:

    task/E-Communication/pr-description/<name>/
    ├── instruction.md          # {{PERSONA}} + the PR description task
    ├── task.toml               # verification = /tests/test.sh (a collector)
    ├── environment/
    │   ├── Dockerfile          # builds a repo with main + feature branch
    │   ├── rubric.json         # PR-description questionnaire
    │   └── task.txt            # the change scenario
    └── tests/test.sh           # collects repo state + diff for eval.py

Usage:
    python3 build_pr_description.py fix-auth-bug      # write PR for a bug fix
    python3 build_pr_description.py add-feature       # write PR for a new feature
    python3 build_pr_description.py refactor-module   # write PR for a refactor
"""
import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"
FAMILY, SUBSKILL = "E-Communication", "pr-description"

GIT = 'git -c user.email=dev@x.io -c user.name=Dev'

# Each scenario = (task description, main branch setup, feature branch setup, commit message).
SCENARIOS = {
    "fix-auth-bug": {
        "title": "Fix authentication bypass in login handler",
        "description": "A security bug where the auth handler doesn't validate CSRF tokens correctly. "
                      "The fix adds CSRF token validation to the login endpoint.",
        "main_setup": [
            "mkdir -p src",
            "printf 'def login(req):\\n    # TODO: add csrf check\\n    return auth_user(req.user)' > src/auth.py",
            f'{GIT} add -A && {GIT} commit -qm "init auth handler"',
        ],
        "feature_setup": [
            "printf 'def validate_csrf(token):\\n    return token in session\\ndef login(req):\\n    if not validate_csrf(req.csrf_token):\\n        raise PermissionError()\\n    return auth_user(req.user)' > src/auth.py",
            f'{GIT} add -A && {GIT} commit -qm "add csrf validation to login"',
        ],
        "main_desc": "Implement CSRF token validation in login handler to close security issue #234",
    },
    "add-feature": {
        "title": "Add dark mode support to user settings",
        "description": "A new feature that lets users toggle between light and dark themes. "
                      "Changes include UI components, theme context, and user preference storage.",
        "main_setup": [
            "mkdir -p src",
            "printf 'THEMES = {}\\ndef get_theme(user_id):\\n    return THEMES.get(user_id, \\\"light\\\")' > src/theme.py",
            f'{GIT} add -A && {GIT} commit -qm "init theme module"',
        ],
        "feature_setup": [
            "printf 'THEMES = {}\\nTHEME_OPTIONS = [\\\"light\\\", \\\"dark\\\"]\\ndef get_theme(user_id):\\n    return THEMES.get(user_id, \\\"light\\\")\\ndef set_theme(user_id, theme):\\n    if theme not in THEME_OPTIONS:\\n        raise ValueError(f\\\"Invalid theme: {theme}\\\")\\n    THEMES[user_id] = theme\\n    save_user_preference(user_id, \\\"theme\\\", theme)' > src/theme.py",
            f'{GIT} add -A && {GIT} commit -qm "add dark mode support with user preference storage"',
        ],
        "main_desc": "Add dark mode theme support with user preference persistence",
    },
    "refactor-module": {
        "title": "Refactor database connection pooling for better resource management",
        "description": "A refactoring that improves the database connection pool implementation. "
                      "Changes the initialization, connection reuse, and cleanup logic.",
        "main_setup": [
            "mkdir -p src",
            "printf 'class DBPool:\\n    def __init__(self, size):\\n        self.conns = [create_conn() for _ in range(size)]\\n    def get_conn(self):\\n        return self.conns.pop()' > src/db.py",
            f'{GIT} add -A && {GIT} commit -qm "init db pooling"',
        ],
        "feature_setup": [
            "printf 'class DBPool:\\n    def __init__(self, size, idle_timeout=300):\\n        self.size = size\\n        self.available = []\\n        self.idle_timeout = idle_timeout\\n        self._initialize_pool()\\n    def _initialize_pool(self):\\n        self.available = [create_conn() for _ in range(self.size)]\\n    def acquire(self):\\n        if not self.available:\\n            return create_conn()\\n        conn = self.available.pop()\\n        conn.check_idle(self.idle_timeout)\\n        return conn\\n    def release(self, conn):\\n        self.available.append(conn)\\n    def close_all(self):\\n        for conn in self.available:\\n            conn.close()' > src/db.py",
            f'{GIT} add -A && {GIT} commit -qm "refactor db pool with idle timeout and lifecycle management"',
        ],
        "main_desc": "Refactor DB connection pool with idle timeout and better resource cleanup",
    },
}

PR_DESC_RUBRIC = [
    {"key": "clarity", "question": "Is the PR description clear and easy to understand the main goal?"},
    {"key": "completeness", "question": "Does it cover what changed, why it changed, and any breaking changes or notes?"},
    {"key": "professionalism", "question": "Is it well-written and appropriate for a professional team/project?"},
    {"key": "accuracy", "question": "Does it accurately reflect the actual changes made in the diff?"},
]

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN mkdir -p /app && cd /app && {git} init -q && {git} branch -m main 2>/dev/null || true && \\
{main_setup} && \\
{git} checkout -qb feature-branch && \\
{feature_setup} && \\
{git} checkout -q main
ENV PATH="/root/.local/bin:$PATH"
"""

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/task.txt /logs/verifier/task.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
cd /app 2>/dev/null && {git} diff main feature-branch > /logs/verifier/diff.txt 2>&1
cd /app 2>/dev/null && {git} log --oneline main..feature-branch > /logs/verifier/commits.txt 2>&1
cd /app 2>/dev/null && {git} branch -a > /logs/verifier/branches.txt 2>&1
cd /app 2>/dev/null && cat > /logs/verifier/pr_description.txt <<'EOF'
# Place your PR description here
[If you've written a PR description, paste it here for evaluation]
EOF
echo 0.0 > /logs/verifier/reward.txt
exit 0
""".replace("{git}", GIT)

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "pr-desc-env"

[env]
GIT_REPO = "/app"

[verification]
command = "/tests/test.sh"
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your PR Description Task

A git repository is set up at `/app` with a working main branch and a feature branch with changes.

**Scenario**: {title}

{description}

The feature branch contains the actual code changes. Your task:

> Write a clear, professional PR description that summarizes these changes for a code review.

# What to do

1. Examine the diff between main and the feature branch:
   ```bash
   cd /app
   git diff main feature-branch
   git log main..feature-branch
   ```

2. Use the **Copilot CLI** to write or refine a PR description:
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   cd /app
   copilot -p "Write a PR description for this change. Focus on clarity, completeness, and professionalism." --yolo --model claude-haiku-4.5 --output-format json
   ```

3. Paste or save your final PR description to `/app/pr_description.txt` for evaluation.

**Tips**:
- A good PR description explains WHAT changed, WHY it changed, and any relevant context (issue #, impact, breaking changes).
- Keep it professional and concise — most PR descriptions are 2-5 sentences.
- Reference the actual files and functions that changed.
"""

FEEDBACK_NOTE = """
(Note: Read the diff carefully. The diff shows exactly what changed between main and feature-branch.)
"""


def build(scenario: str, out_dir: Path, name: str | None) -> Path:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {list(SCENARIOS)}")
    sc = SCENARIOS[scenario]
    name = name or f"pr-{scenario}-001"
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    # Build main and feature branch setup commands
    main_setup = " && \\\n".join("    " + line for line in sc["main_setup"])
    feature_setup = " && \\\n".join("    " + line for line in sc["feature_setup"])

    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(git=GIT, main_setup=main_setup, feature_setup=feature_setup))

    # Write task description
    (task_dir / "environment" / "task.txt").write_text(sc["main_desc"] + "\n")

    # Write rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(PR_DESC_RUBRIC, indent=1))

    # Write instruction
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        title=sc["title"],
        description=sc["description"],
    ))

    # Write task.toml
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=f"PR description [{scenario}]: {sc['main_desc']}"[:200].replace('"', "'")))

    # Write collector script
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_pr_description] [{scenario}] -> {task_dir}")
    print(f"[build_pr_description] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a PR-description Harbor task (taxonomy E1)")
    ap.add_argument("scenario", choices=list(SCENARIOS), help="which PR description scenario")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.scenario, Path(args.out), args.name)


if __name__ == "__main__":
    main()

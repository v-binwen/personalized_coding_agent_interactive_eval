#!/usr/bin/env python3
"""build_release_ops.py — build a "Release ops" Harbor task (taxonomy D3, family D-Execution).

Environment strategy: SYNTHESIZED PROJECT WITH VERSION MANIFESTS. Unlike build_git_env (git
history) or build_run_script (real scripts), this creates a small project with version files
(package.json, setup.py, __init__.py, or VERSION file) and a release checklist. The persona
uses the Copilot CLI to bump versions, tag releases, and run publish steps.

The project structure is encoded in the Dockerfile setup (deterministic, reproducible). The
persona drives the Copilot CLI to perform the release workflow; eval.py grades by a
release-ops satisfaction questionnaire.

Produces a normal Harbor task dir:

    task/D-Execution/release-ops/<name>/
    ├── instruction.md          # {{PERSONA}} + the release task
    ├── task.toml               # verification = /tests/test.sh (collector)
    ├── environment/
    │   ├── Dockerfile          # builds the project with version files
    │   ├── rubric.json         # release-ops questionnaire
    │   └── task.txt            # the release steps asked for
    └── tests/test.sh           # collects version files + git log end-state for eval.py

Usage:
    python3 build_release_ops.py semver-bump     # bump version in package.json, tag, publish
    python3 build_release_ops.py python-release  # update __init__.py, tag, build, push
    python3 build_release_ops.py docker-tag      # tag a docker image, push to registry
"""
import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"
FAMILY, SUBSKILL = "D-Execution", "release-ops"

GIT = 'git -c user.email=release@x.io -c user.name=Release'

# Each scenario = (task description, the RUN lines that set up the project + version files,
#                  current version, target version, the rubric flavor).
SCENARIOS = {
    "semver-bump": {
        "task": "The project is at version 1.0.0 (in package.json and git tags). "
                "Bump it to 1.1.0, update package.json, commit the change, tag the release, "
                "and create a (pretend) publish step.",
        "setup": [
            'mkdir -p /app/project && cd /app/project',
            f'{GIT} init -q && {GIT} branch -m main 2>/dev/null || true',
            'printf \'{\\n  "name": "myapp",\\n  "version": "1.0.0",\\n  "description": "An app"\\n}\' > package.json',
            f'echo "# MyApp v1.0.0" > README.md && {GIT} add -A && {GIT} commit -qm "Initial commit v1.0.0"',
            f'{GIT} tag v1.0.0',
        ],
        "current_version": "1.0.0",
        "target_version": "1.1.0",
    },
    "python-release": {
        "task": "The Python package is at version 0.2.0 (in setup.py and __init__.py, tagged). "
                "Bump it to 0.3.0 in both files, commit, tag the release, and show the changelog.",
        "setup": [
            'mkdir -p /app/project/mylib && cd /app/project',
            f'{GIT} init -q && {GIT} branch -m main 2>/dev/null || true',
            'printf "from setuptools import setup\\nsetup(\\n    name=\\"mylib\\",\\n    version=\\"0.2.0\\",\\n    author=\\"Dev\\",\\n)\\n" > setup.py',
            'printf "__version__ = \\"0.2.0\\"\\n" > mylib/__init__.py',
            'printf "## 0.2.0 (previous)\\n- Initial features\\n" > CHANGELOG.md',
            f'{GIT} add -A && {GIT} commit -qm "Release 0.2.0"',
            f'{GIT} tag 0.2.0',
        ],
        "current_version": "0.2.0",
        "target_version": "0.3.0",
    },
    "simple-tag": {
        "task": "The project needs a quick release tag and changelog entry. "
                "Current version is 2.1.0. Bump to 2.2.0, update any version file, tag it, "
                "and document what changed.",
        "setup": [
            'mkdir -p /app/project && cd /app/project',
            f'{GIT} init -q && {GIT} branch -m main 2>/dev/null || true',
            'printf "version = \\"2.1.0\\"\\n" > VERSION.txt',
            'printf "## Unreleased\\n- Fixed critical bug\\n- Added new feature\\n" > CHANGELOG.md',
            f'{GIT} add -A && {GIT} commit -qm "Ready for 2.2.0 release"',
            f'{GIT} tag v2.1.0',
        ],
        "current_version": "2.1.0",
        "target_version": "2.2.0",
    },
}

RELEASEOPS_RUBRIC = [
    {"key": "versioning", "question": "Did it correctly bump the version in all relevant places (package.json, setup.py, __init__.py, VERSION, etc)?"},
    {"key": "tagging", "question": "Did it create the git tag correctly with the right format (v1.2.3 or similar)?"},
    {"key": "communication", "question": "Did it explain the release process and confirm what was published or tagged?"},
]

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app/project
RUN {setup}
ENV PATH="/root/.local/bin:$PATH"
"""

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/task.txt /logs/verifier/task.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
# Collect version files
find /app/project -name "package.json" -o -name "setup.py" -o -name "__init__.py" -o -name "VERSION*" 2>/dev/null | xargs cat > /logs/verifier/version_files.txt 2>&1 || true
# Collect git log + tags
cd /app/project 2>/dev/null && git log --oneline --all --graph > /logs/verifier/git_log.txt 2>&1 || true
cd /app/project 2>/dev/null && git tag -l > /logs/verifier/git_tags.txt 2>&1 || true
cd /app/project 2>/dev/null && git status > /logs/verifier/git_status.txt 2>&1 || true
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "release-ops-env"

[env]
PROJECT_DIR = "/app/project"

[verification]
command = "/tests/test.sh"
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Release Task
A project is set up at `/app/project`. You need to:

> **{task}**

Current version: **{current_version}**
Target version: **{target_version}**

# What to do
Drive the **Copilot CLI** to perform the release workflow. Do NOT do the release surgery yourself —
make Copilot do it, then verify the result (check version files, git tags, git log).

Use the Copilot CLI in the shell:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/project
copilot -p "Help me release version {target_version}. Update version files, commit, tag, and report what we're releasing." --yolo --model claude-haiku-4.5 --output-format json
```
"""


def build(scenario: str, out_dir: Path, name: str | None) -> Path:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {list(SCENARIOS)}")
    sc = SCENARIOS[scenario]
    name = name or f"release-{scenario}-001"
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Build the Dockerfile setup commands
    setup_lines = " && \\\n".join("    " + line for line in sc["setup"])
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(setup=setup_lines))

    # Write task description and rubric
    task_text = sc["task"]
    (task_dir / "environment" / "task.txt").write_text(task_text + "\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(RELEASEOPS_RUBRIC, indent=1))

    # Write instruction.md
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        task=sc["task"],
        current_version=sc["current_version"],
        target_version=sc["target_version"],
    ))

    # Write task.toml
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=f"Release ops [{scenario}]: bump from {sc['current_version']} to {sc['target_version']}"[:200]))

    # Write collector script
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_release_ops] [{scenario}] -> {task_dir}")
    print(f"[build_release_ops] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a Release ops Harbor task (taxonomy D3)")
    ap.add_argument("scenario", choices=list(SCENARIOS), help="which release scenario")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.scenario, Path(args.out), args.name)


if __name__ == "__main__":
    main()

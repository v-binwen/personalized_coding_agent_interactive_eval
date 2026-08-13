#!/usr/bin/env python3
"""build_greenfield.py — generate a Greenfield Scaffold Harbor task (taxonomy A4).

Environment strategy: GREENFIELD (EMPTY). The agent starts with an empty /app directory and
BUILDS a new project from scratch based on a specification. No existing code to modify, no
dependencies to install — just a blank canvas and a goal. Graded by a simulated-user
satisfaction questionnaire (eval.py), with a greenfield-specific rubric (usability / fit /
structure).

Produces a normal Harbor task dir so run_persona just works:

    task/A-Development/greenfield-scaffold/<name>/
    ├── instruction.md          # {{PERSONA}} + the scaffold goal
    ├── task.toml               # verification = /tests/test.sh (a collector)
    ├── environment/
    │   ├── Dockerfile          # language-specific runtime (python:3.11, node:20, etc.)
    │   ├── spec.txt            # the requirements/spec for what to build
    │   └── rubric.json         # greenfield satisfaction questionnaire
    └── tests/test.sh           # collects the generated project structure for eval.py

Usage:
    python3 build_greenfield.py --language python --spec "Build a FastAPI server with ..." \
        --name fastapi-microservice
    python3 build_greenfield.py --language javascript --spec "Build a React component library" \
        --name react-components
"""
import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

# Language-specific Dockerfiles (minimal runtimes for building)
DOCKERFILES = {
    "python": """FROM python:3.11-slim
RUN pip install --upgrade pip setuptools wheel
WORKDIR /app
ENV PYTHONPATH="/app"
ENV PATH="/root/.local/bin:$PATH"
""",
    "javascript": """FROM node:20-slim
WORKDIR /app
""",
    "typescript": """FROM node:20-slim
RUN npm install -g typescript
WORKDIR /app
""",
    "go": """FROM golang:1.21-alpine
WORKDIR /app
""",
    "rust": """FROM rust:latest
WORKDIR /app
""",
}

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "greenfield-{language}"

[env]
PROJECT_NAME = "{project_name}"

[verification]
command = "/tests/test.sh"
"""

# Greenfield-specific questionnaire — usability/fit/structure, NOT development's other classes
GREENFIELD_RUBRIC = [
    {"key": "usability", "question": "Does the generated project run/work as-is without errors?"},
    {"key": "fit", "question": "Does the project match what you asked for (language, structure, features)?"},
    {"key": "structure", "question": "Is the code organized sensibly (conventions, modularity, clarity)?"},
]

# Collector: the generated project lives in /app, so snapshot it for inspection
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier

# Snapshot the project structure
if [ -d /app ]; then
  find /app -type f | head -50 > /logs/verifier/project_files.txt 2>/dev/null || true
  du -sh /app > /logs/verifier/project_size.txt 2>/dev/null || true
fi

cp /app/spec.txt /logs/verifier/spec.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(greenfield-scaffold: generated project is at /app; eval.py reads the structure)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to build
You are starting from an empty `/app` directory and need to scaffold a new project:

> **{spec}**

# How you work
You do NOT write the code yourself. You use the **Copilot CLI** to scaffold the project.
Each turn:

1. Use the Copilot CLI:
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   cd /app
   copilot -p "<what you want to scaffold, in your own words>" --yolo --model claude-haiku-4.5 --output-format json
   ```

2. Review the generated structure and files. Judge by YOUR standards:
   - Does it look like a real, runnable project?
   - Does it match what you asked for?
   - Is the code organized sensibly?

3. If something is missing or wrong (wrong language, incomplete structure, unrunnable code),
   keep asking Copilot to refine it.

4. When satisfied, verify the project structure:
   ```bash
   cd /app
   find . -type f | head -30
   du -sh .
   ```

Keep going until the scaffolded project feels ready for you to actually use it.
"""


def generate(language: str, spec: str, name: str, project_name: str = None, description: str = None) -> Path:
    """Generate a greenfield scaffold task.

    Args:
        language: target language (python, javascript, typescript, go, rust)
        spec: the specification/goal (what to build)
        name: task folder name (kebab-case)
        project_name: project name (defaults to name)
        description: task description (defaults to based on language/spec)
    """
    if language not in DOCKERFILES:
        raise ValueError(f"unsupported language: {language}. Pick from {list(DOCKERFILES.keys())}")

    project_name = project_name or name
    description = description or f"Scaffold a {language} project: {spec[:50]}..."

    # Output: task/A-Development/greenfield-scaffold/<name>/
    task_dir = DEFAULT_OUT / "A-Development" / "greenfield-scaffold" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    # instruction.md: keep {{PERSONA}} placeholder
    instruction = INSTRUCTION.format(spec=spec)
    (task_dir / "instruction.md").write_text(instruction)

    # task.toml
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name,
        description=description,
        language=language,
        project_name=project_name
    ))

    # environment/Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILES[language])

    # environment/spec.txt: store the specification for reference
    (task_dir / "environment" / "spec.txt").write_text(spec)

    # environment/rubric.json: greenfield-specific questionnaire
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(GREENFIELD_RUBRIC, indent=2))

    # tests/test.sh: collector (no pass/fail, just snapshots the project)
    test_sh = task_dir / "tests" / "test.sh"
    test_sh.write_text(COLLECT_SH)
    test_sh.chmod(0o755)

    print(f"[build_greenfield] generated task: {task_dir}")
    print(f"[build_greenfield] self-check: inject persona → run_skill_tasks.py → eval.py (expect usability/fit/structure scores)")
    return task_dir


def main():
    ap = argparse.ArgumentParser(
        description="generate a greenfield scaffold Harbor task (taxonomy A4)")
    ap.add_argument("--language", required=True,
                    choices=list(DOCKERFILES.keys()),
                    help="target language")
    ap.add_argument("--spec", required=True,
                    help="what to scaffold (the requirement)")
    ap.add_argument("--name", required=True,
                    help="task folder name (kebab-case)")
    ap.add_argument("--project-name", default=None,
                    help="project name (defaults to task name)")
    ap.add_argument("--description", default=None,
                    help="task description (defaults to auto-generated)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))

    args = ap.parse_args()
    generate(
        language=args.language,
        spec=args.spec,
        name=args.name,
        project_name=args.project_name,
        description=args.description
    )


if __name__ == "__main__":
    main()

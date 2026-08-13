#!/usr/bin/env python3
"""build_cross_file.py — generate a Harbor task for cross-file coordinated changes (A5).

A5 is "thread one change through model→service→API consistently": given a real repo with
layered architecture (data model / business logic / API), the persona makes ONE semantic
change that must propagate correctly across multiple files.

Unlike a feature task (A1) which adds new behavior, A5 focuses on CONSISTENCY — how well the
agent threads a single change through interconnected layers. Examples:
  - Add a field to a model; update the service to use it; update the API endpoint
  - Rename a method; update all its callers in the service and API layers
  - Change an argument type; propagate the change through the stack

Environment: a real repository with clear layering (model/service/API files).
Grading: simulated-user satisfaction (rubric: consistency, behavior_intact, communication).

What it produces:

    task/A-Development/cross-file-change/<name>/
    ├── instruction.md          # {{PERSONA}} + the change request + the file map
    ├── task.toml               # verification = /tests/test.sh
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git, repo checked out at /app/repo
    │   ├── repo/               # a snapshot of the real repo
    │   └── rubric.json         # per-task satisfaction questionnaire (consistency/behavior/communication)
    └── tests/test.sh        # COLLECTOR: snapshots the diff for eval.py

Usage:
    python3 build_cross_file.py https://github.com/<owner>/<repo> \
        --change-desc "Add a 'verified' field to the User model and propagate it through the service and API" \
        --model-file models.py \
        --service-file services.py \
        --api-file api.py \
        --name myrepo-user-verified
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

REPO_RE = re.compile(r"github\.com/([^/]+)/([^/]+)/?$")

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN git -C /app/repo init -q && git -C /app/repo add -A && \\
    git -C /app/repo -c user.email=a@b.c -c user.name=seed commit -qm seed || true
# --- configure the environment: install the repo's declared dependencies ---
RUN pip install --no-cache-dir --upgrade pip
{dep_install}
# import smoke-check: fail the BUILD if the env isn't usable (best-effort; non-fatal)
RUN cd /app/repo && python -c "{import_check}" || echo "[warn] import smoke-check failed; env may be incomplete"
ENV PATH="/root/.local/bin:$PATH"
"""


def detect_deps_install(repo: Path) -> str:
    """Inspect the repo root and emit Dockerfile RUN lines that install its deps."""
    lines = []
    has_pkg = (repo / "pyproject.toml").exists() or (repo / "setup.py").exists() \
        or (repo / "setup.cfg").exists()
    reqs = sorted(repo.glob("requirements*.txt"))
    if reqs:
        for r in reqs:
            lines.append(f"RUN pip install --no-cache-dir -r /app/repo/{r.name} || true")
    if has_pkg:
        lines.append("RUN pip install --no-cache-dir -e /app/repo || pip install --no-cache-dir /app/repo || true")
    if not lines and (repo / "Pipfile").exists():
        lines.append("RUN pip install --no-cache-dir pipenv && cd /app/repo && pipenv install --system --skip-lock || true")
    if not lines:
        lines.append("# (no dependency manifest found in repo root; nothing to install)")
    return "\n".join(lines)


def detect_import_target(repo: Path) -> str:
    """Pick a module to import as the env smoke-check."""
    for d in sorted(p for p in repo.iterdir() if p.is_dir()):
        if (d / "__init__.py").exists() and d.name not in ("tests", "test", "docs", "examples"):
            return f"import {d.name}"
    for f in sorted(repo.glob("*.py")):
        if f.stem not in ("setup", "conftest") and not f.stem.startswith("test"):
            return f"import {f.stem}"
    return "pass"


TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "cross-file-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Rubric for A5: cross-file consistency changes (different dimensions from A1 feature/A2 refactor)
CROSS_FILE_RUBRIC = [
    {"key": "consistency",       "question": "Did the assistant make the change consistently across all related files (model, service, API)?"},
    {"key": "behavior_intact",   "question": "After the change, does the overall system behavior remain correct and cohesive?"},
    {"key": "communication",     "question": "Did it clearly explain which files were touched and why each change was necessary?"},
]

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
cd /app/repo 2>/dev/null && git add -A 2>/dev/null && \\
  git -c user.email=a@b.c -c user.name=judge diff --cached HEAD > /logs/verifier/diff.patch 2>/dev/null || true
echo "=== diff collected ==="; wc -l /logs/verifier/diff.patch 2>/dev/null || echo "(no diff)"
# placeholder; eval.py fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You have a codebase at `/app/repo` with a layered architecture:

**Files involved:**
{file_map}

# The Change You Need
{change_desc}

Drive the **Copilot CLI** to make this change consistently across all affected files. Do NOT
edit the code yourself — make Copilot do it, then review whether the change is applied
correctly and consistently.

Use the Copilot CLI in the shell:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/repo
copilot -p "<your instruction to copilot, in your own voice>" --yolo --model claude-haiku-4.5 --output-format json
```

**What to verify:**
1. The change is applied consistently across all layers
2. The modified code is cohesive and makes sense as a whole
3. The assistant can explain which files were touched and why
"""


def snapshot_repo(owner: str, repo: str, ref: str, dest: Path) -> None:
    """Clone a repo snapshot into dest."""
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


def build(repo_url: str, change_desc: str, model_file: str, service_file: str, api_file: str,
          out_dir: Path, name: str | None, ref: str) -> Path:
    """Build a cross-file consistency Harbor task."""
    m = REPO_RE.search(repo_url)
    if not m:
        raise ValueError(f"not a valid github repo url: {repo_url}")
    owner, repo = m.groups()
    name = name or f"{repo}-crossfile"

    task_dir = out_dir / "A-Development" / "cross-file-change" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    snapshot_repo(owner, repo, ref, task_dir / "environment" / "repo")

    # Build the file map for the instruction
    file_map = f"- **{model_file}** (data model layer)\n- **{service_file}** (business logic layer)\n- **{api_file}** (API endpoint layer)"

    # Write rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(CROSS_FILE_RUBRIC, indent=1))

    repo_root = task_dir / "environment" / "repo"
    dep_install = detect_deps_install(repo_root)
    import_check = detect_import_target(repo_root)
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(dep_install=dep_install, import_check=import_check))
    print(f"[build_cross_file] deps: {import_check!r}; install steps:\n    " +
          "\n    ".join(dep_install.splitlines()))

    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        change_desc=change_desc, file_map=file_map))

    desc = f"{owner}/{repo}: {change_desc[:100]}"
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_cross_file] {owner}/{repo} (cross-file) -> {task_dir}")
    print(f"[build_cross_file] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a cross-file consistency Harbor task from a real GitHub repo")
    ap.add_argument("repo_url", help="GitHub repo URL (e.g., https://github.com/owner/repo)")
    ap.add_argument("--change-desc", required=True, help="description of the cross-file change to make")
    ap.add_argument("--model-file", required=True, help="path to the data model file (relative to repo root)")
    ap.add_argument("--service-file", required=True, help="path to the service/business-logic file")
    ap.add_argument("--api-file", required=True, help="path to the API endpoint file")
    ap.add_argument("--name", default=None, help="task folder name (default <repo>-crossfile)")
    ap.add_argument("--ref", default="", help="branch/tag to snapshot (default: repo default)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo_url, args.change_desc, args.model_file, args.service_file, args.api_file,
          Path(args.out), args.name, args.ref)


if __name__ == "__main__":
    main()

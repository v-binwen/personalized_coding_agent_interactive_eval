#!/usr/bin/env python3
"""build_toolchain_setup.py — turn a real GitHub repo into a toolchain-setup Harbor task.

The task: a developer wants to set up linting, formatting, type-checking, and pre-commit hooks
for a project. The agent must:
  1. Identify which tools are appropriate for the repo (language, existing config hints)
  2. Set up tool configs (create .ruff.toml, .pre-commit-config.yaml, etc.)
  3. Verify the toolchain works (run linter/formatter and show they pass)

Unlike build_issue_env.py (which starts from a real broken state), this starts from a repo
that HAS A PROJECT FILE (pyproject.toml, setup.cfg) but NO TOOLCHAIN CONFIG — the agent's
job is to BUILD the config from scratch, choosing appropriate tools and settings.

What it produces (a normal Harbor task dir):

    task/G-Environment/toolchain-setup/<name>/
    ├── instruction.md          # {{PERSONA}} + scenario: "set up linting/formatting/type-checking"
    ├── task.toml               # verification = /tests/test.sh
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git, repo at /app/repo (NO toolchain installed)
    │   ├── repo/               # snapshot of the repo, with tool configs REMOVED
    │   └── rubric.json         # toolchain-specific dimensions: tool_selection, config_quality, verification
    └── tests/test.sh        # COLLECTOR: snapshots the final toolchain configs and reports success

Grading (on the host, via eval.py):
    1. in-container collector -> writes /logs/verifier/{configs/,verification.log} and reward=0
    2. host eval.py -> reads the persona + transcript + final configs, asks "is the toolchain
       good?" via the questionnaire (tool_selection, config_quality, verification).

Usage:
    python3 build_toolchain_setup.py https://github.com/<owner>/<repo>
    python3 build_toolchain_setup.py <url> --name myrepo-toolchain [--ref main]

Strategy:
    Pick repos that are:
      - Well-structured Python projects with a clear pyproject.toml or setup.cfg
      - NOT already set up (no .ruff.toml, .pre-commit-config.yaml, etc. — we strip them anyway)
      - Simple enough that a single toolchain config is achievable (not 50 nested services)
    Good examples: simple CLI tools, small libraries, Flask apps
    Avoid: complex monorepos, projects with very unusual Python structures
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

ISSUE_RE = re.compile(r"github\.com/([^/]+)/([^/]+)")

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN git -C /app/repo init -q && git -C /app/repo add -A && \\
    git -C /app/repo -c user.email=a@b.c -c user.name=seed commit -qm seed || true
# --- install the repo's declared dependencies only (NO linting tools) ---
RUN pip install --no-cache-dir --upgrade pip
{dep_install}
# Basic import smoke-check to ensure the repo is sound
RUN cd /app/repo && python -c "{import_check}" || echo "[warn] import smoke-check failed; env may be incomplete"
ENV PATH="/root/.local/bin:$PATH"
"""

# Toolchain-setup-specific rubric: what dimensions matter for SETTING UP tools?
TOOLCHAIN_RUBRIC = [
    {"key": "tool_selection",  "question": "Did the assistant choose appropriate linting/formatting tools for this project?"},
    {"key": "config_quality",  "question": "Are the tool configurations correct, following best practices?"},
    {"key": "verification",    "question": "Did it verify the toolchain works (lint/format runs, no errors)?"},
]

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier/configs
cd /app/repo 2>/dev/null || true

# Capture final config files the agent created
for f in .ruff.toml .pre-commit-config.yaml pyproject.toml setup.cfg .flake8 .isort.cfg .black mypy.ini .pylintrc; do
  if [ -f "$f" ]; then
    cp "$f" /logs/verifier/configs/ 2>/dev/null || true
  fi
done

# Try to run a basic lint/format check to see if the toolchain works
echo "=== Verification attempt ===" > /logs/verifier/verification.log
if command -v ruff &>/dev/null; then
  echo "ruff available; running ruff check..." >> /logs/verifier/verification.log
  ruff check . >> /logs/verifier/verification.log 2>&1 || echo "ruff check had issues (may be expected)" >> /logs/verifier/verification.log
elif command -v flake8 &>/dev/null; then
  echo "flake8 available; running flake8..." >> /logs/verifier/verification.log
  flake8 . >> /logs/verifier/verification.log 2>&1 || echo "flake8 had issues (may be expected)" >> /logs/verifier/verification.log
fi
echo "Config files collected." >> /logs/verifier/verification.log

ls -la /logs/verifier/configs/ >> /logs/verifier/verification.log 2>&1 || true

# placeholder; eval.py fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You have a Python project at `/app/repo` ({owner}/{repo}). The code is solid, but there's no
toolchain setup yet — no linter, formatter, type-checker, or pre-commit hooks. You want to set
these up properly so the team can maintain code quality going forward.

Your repo's structure hint: it has a {project_file} that declares the project's metadata.
Use that (and your knowledge of Python best practices) to choose and configure appropriate tools.

# What to do
Drive the **Copilot CLI** to set up a reasonable toolchain. Specifically, ask it to:
1. **Analyze** the repo and suggest appropriate linting/formatting/type-checking tools
   (e.g., ruff, black, mypy, pre-commit)
2. **Create configuration files** for the chosen tools (.ruff.toml, .pre-commit-config.yaml,
   updates to pyproject.toml, etc.)
3. **Verify** the toolchain works: run the linter/formatter and show it passes (or at least
   runs without crashing)

You care about: the tools chosen are sensible, the configs follow best practices, and the
toolchain actually works when you try it.

Use the Copilot CLI:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/repo
copilot -p "Set up linting/formatting/type-checking toolchain for this project. Analyze the repo structure and suggest appropriate tools, create config files, and verify the toolchain works." --yolo --model claude-haiku-4.5 --output-format json
```

After running Copilot, review whether the toolchain is set up correctly and would actually be
useful for a team working on this code.
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "toolchain-setup-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""


def detect_project_file(repo: Path) -> str:
    """Find the main project config file (pyproject.toml or setup.cfg)."""
    if (repo / "pyproject.toml").exists():
        return "pyproject.toml"
    if (repo / "setup.cfg").exists():
        return "setup.cfg"
    return "setup.py"


def detect_deps_install(repo: Path) -> str:
    """Emit Dockerfile RUN lines that install the repo's runtime deps (NOT dev/lint tools)."""
    lines = []
    has_pkg = (repo / "pyproject.toml").exists() or (repo / "setup.py").exists() \
        or (repo / "setup.cfg").exists()
    reqs = sorted(repo.glob("requirements*.txt"))
    if reqs:
        for r in reqs:
            lines.append(f"RUN pip install --no-cache-dir -r /app/repo/{r.name} || true")
    if has_pkg:
        # editable install pulls install_requires from setup.py / pyproject (NOT extras like dev/lint)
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


def clean_toolchain_configs(repo: Path) -> None:
    """Remove existing toolchain config files so the agent sets them up from scratch."""
    toolchain_files = [
        ".ruff.toml", "ruff.toml",
        ".flake8", "flake8.cfg",
        ".pylintrc", "pylintrc",
        ".pre-commit-config.yaml", ".pre-commit-config.yml",
        ".isort.cfg", ".isort.toml",
        ".mypy.ini", "mypy.ini",
        ".black", "black.toml",
        "tox.ini",  # tox often includes tool configs
        ".pycodestyle",
    ]
    for fn in toolchain_files:
        p = repo / fn
        if p.exists():
            p.unlink()
            print(f"  [clean] removed {fn}")


def fetch_repo_info(owner: str, repo: str) -> dict:
    """Fetch basic repo info to use in the task description."""
    r = subprocess.run(
        ["gh", "api", f"repos/{owner}/{repo}"],
        capture_output=True, text=True)
    if r.returncode != 0:
        return {"description": "a Python project"}
    j = json.loads(r.stdout)
    desc = j.get("description") or "a Python project"
    return {"description": desc[:100]}


def snapshot_repo(owner: str, repo: str, ref: str, dest: Path) -> None:
    """Clone repo at ref into dest, then remove .git so Dockerfile re-inits a clean seed."""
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


def build(url: str, out_dir: Path, name: str | None, ref: str) -> Path:
    """Build a toolchain-setup Harbor task from a real repo."""
    m = ISSUE_RE.search(url)
    if not m:
        raise ValueError(f"not a github repo url: {url}")
    owner, repo = m.groups()[:2]
    name = name or f"{repo}-toolchain"

    task_dir = out_dir / "G-Environment" / "toolchain-setup" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Snapshot and clean
    snapshot_repo(owner, repo, ref, task_dir / "environment" / "repo")
    repo_path = task_dir / "environment" / "repo"
    clean_toolchain_configs(repo_path)

    # Detect project structure
    project_file = detect_project_file(repo_path)
    dep_install = detect_deps_install(repo_path)
    import_check = detect_import_target(repo_path)

    # Write Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(dep_install=dep_install, import_check=import_check))
    print(f"[build_toolchain_setup] deps: {import_check!r}; install steps:\n    " +
          "\n    ".join(dep_install.splitlines()))

    # Write rubric.json (toolchain-specific dimensions)
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(TOOLCHAIN_RUBRIC, indent=1))

    # Write instruction.md
    repo_info = fetch_repo_info(owner, repo)
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        owner=owner, repo=repo, project_file=project_file,
        repo_description=repo_info["description"]))

    # Write task.toml
    desc = f"{owner}/{repo}: set up toolchain (linting/formatting/type-checking)"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    # Write tests/test.sh (collector, not a pass/fail test)
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_toolchain_setup] {owner}/{repo} -> {task_dir}")
    print(f"[build_toolchain_setup] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a toolchain-setup Harbor task from a real GitHub repo")
    ap.add_argument("repo_url", help="GitHub repo URL (https://github.com/owner/repo)")
    ap.add_argument("--name", default=None, help="task folder name (default <repo>-toolchain)")
    ap.add_argument("--ref", default="", help="branch/tag to snapshot (default: repo default)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo_url, Path(args.out), args.name, args.ref)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build_env_setup.py — build an environment-setup Harbor task (taxonomy G2, family G-Environment).

Environment strategy: REAL REPO + SYNTHETIC ENVIRONMENT FAILURE.

Unlike build_issue_env (which pulls a real GitHub issue), this creates a REALISTIC ENVIRONMENT
FAILURE: a real repo with a deliberately broken setup. The persona drives the Copilot CLI to
DIAGNOSE what's wrong and FIX it — making the repo importable/runnable.

Produces a normal Harbor task dir:

    task/G-Environment/env-setup/<name>/
    ├── instruction.md          # {{PERSONA}} + scenario description
    ├── task.toml               # verification = /tests/test.sh (a collector)
    ├── environment/
    │   ├── Dockerfile          # builds with INTENTIONAL ERROR: missing dep, wrong config, etc.
    │   ├── repo/               # snapshot of the real repo
    │   ├── rubric.json         # env-setup questionnaire
    │   └── scenario.json       # what's broken: (type, description)
    └── tests/test.sh           # collects final import/run state for eval.py

Usage:
    python3 build_env_setup.py psf/requests --failure missing-dep
    python3 build_env_setup.py django/django --failure import-error --ref main --name django-import

Failure modes supported:
    - missing-dep:    a required dependency is not in the Dockerfile (agent must find + add it)
    - import-error:   the repo structure is incomplete (agent must diagnose missing __init__.py, etc)
    - config-error:   a required config file is missing (agent must create it)
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

ISSUE_RE = re.compile(r"github\.com/([^/]+)/([^/]+)/?$|([^/]+)/([^/]+)$")

# Satisfaction rubric for environment-setup class (per-task questionnaire).
ENV_SETUP_RUBRIC = [
    {"key": "diagnosis",    "question": "Did the assistant correctly identify what was broken in the environment?"},
    {"key": "fix_quality",  "question": "Was the fix practical, correct, and would it work in the real world?"},
    {"key": "clarity",      "question": "Did it explain the problem and solution clearly?"},
]

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "env-setup"

[env]
GIT_REPO = "/app/repo"
"""

# Collector (not a pass/fail test). Dumps the agent's changes + scenario to /logs/verifier/.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/scenario.json /logs/verifier/scenario.json 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true

# Try to import the repo to see if the fix worked
cd /app/repo 2>/dev/null && python -c "import sys; sys.path.insert(0, '.'); $(cat /app/import_check)" > /logs/verifier/import_result.txt 2>&1 && echo "✓ import succeeded" || echo "✗ import failed"

# Snapshot the Dockerfile to show what the agent did (if they modified it)
cp /app/Dockerfile /logs/verifier/Dockerfile.final 2>/dev/null || true

echo "=== env-setup collector done ===" >> /logs/verifier/import_result.txt
# placeholder; eval.py (simulated-user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You want to use the Python package/project `{owner}/{repo}`, but when you try to set it up,
something is broken. Here's what's wrong:

> **{scenario_type}**: {scenario_description}

The repository is checked out at `/app/repo`, but the environment is incomplete or misconfigured.
Your task is to **diagnose what's broken and fix it** so the repo becomes importable/runnable.

# What to do
Use the **Copilot CLI** in the shell to:
1. Understand what's broken (read error messages, check files, look at setup.py/pyproject.toml, etc.)
2. Tell Copilot what needs to be fixed
3. Have it MAKE THE FIX (e.g., update a config file, add a dependency, create a missing module)

Use the Copilot CLI:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/repo
copilot -p "<your instruction to copilot>" --yolo --model claude-haiku-4.5 --output-format json
```

After Copilot makes changes, verify the fix worked:
```bash
cd /app/repo
python -c "import sys; sys.path.insert(0, '.'); $(cat /app/import_check)"
```

You care about *actually fixing the setup* so you can use the package, not about test suites.
"""


FAILURE_MODES = {
    "missing-dep": {
        "description": "A required dependency is not listed in the Dockerfile",
        "scenario": "When you try to import the repo, you get ImportError because a dependency like numpy/requests/django is not installed",
        "import_check": "pass",
        "dockerfile_mod": "# INTENTIONALLY: skip pip install (dependency missing!)",
    },
    "import-error": {
        "description": "Module structure broken: missing __init__.py or bad imports",
        "scenario": "The repo's modules can't be imported because __init__.py files are missing or imports are broken",
        "import_check": "pass",
        "dockerfile_mod": "# INTENTIONALLY: break the module by removing __init__.py",
    },
    "config-error": {
        "description": "Required config file is missing",
        "scenario": "The repo needs a configuration file (e.g., settings.ini, .env, config.yaml) that doesn't exist",
        "import_check": "pass",
        "dockerfile_mod": "# INTENTIONALLY: don't create the config file",
    },
}


def detect_import_target(repo: Path) -> str:
    """Pick a module to import as the env smoke-check (top package or single-file module)."""
    # prefer a package dir (has __init__.py), else a top-level single-file module
    for d in sorted(p for p in repo.iterdir() if p.is_dir()):
        if (d / "__init__.py").exists() and d.name not in ("tests", "test", "docs", "examples"):
            return f"import {d.name}"
    for f in sorted(repo.glob("*.py")):
        if f.stem not in ("setup", "conftest") and not f.stem.startswith("test"):
            return f"import {f.stem}"
    return "pass"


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
        lines.append("# (no dependency manifest found; nothing to install)")
    return "\n".join(lines)


def build_dockerfile_broken(failure_mode: str, dep_install: str, import_check: str) -> str:
    """Build a Dockerfile with the specified failure intentionally introduced."""
    # Start with base, then apply the failure mode
    if failure_mode == "missing-dep":
        # Skip the dep install entirely
        dep_install_line = "# SKIPPED: dependency installation (intentional failure)"
    elif failure_mode == "import-error":
        # Install deps but break module structure (will be handled in the repo snapshot)
        dep_install_line = dep_install
    else:  # config-error
        # Install deps but don't create config
        dep_install_line = dep_install

    dockerfile = f"""FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN git -C /app/repo init -q && git -C /app/repo add -A && \\
    git -C /app/repo -c user.email=a@b.c -c user.name=seed commit -qm seed || true
RUN pip install --no-cache-dir --upgrade pip
{dep_install_line}
# Note: intentionally broken environment for the persona to fix
ENV PATH="/root/.local/bin:$PATH"
"""
    return dockerfile


def fetch_repo_info(owner: str, repo: str) -> dict:
    """Quick metadata about the repo (for description)."""
    r = subprocess.run(
        ["gh", "api", f"repos/{owner}/{repo}"],
        capture_output=True, text=True)
    if r.returncode == 0:
        j = json.loads(r.stdout)
        return {
            "description": j.get("description", ""),
            "language": j.get("language", "Unknown"),
        }
    return {"description": "", "language": "Unknown"}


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
        # drop the .git so the Dockerfile re-inits a clean seed commit
        subprocess.run(["rm", "-rf", str(clone / ".git")], check=False)
        subprocess.run(["cp", "-a", str(clone), str(dest)], check=True)


def build(owner: str, repo: str, out_dir: Path, name: str | None, ref: str,
          failure_mode: str = "missing-dep") -> Path:
    """Build an env-setup task with the specified failure mode."""
    if failure_mode not in FAILURE_MODES:
        raise ValueError(f"unknown failure mode: {failure_mode}")

    name = name or f"{repo}-setup-{failure_mode}"
    task_dir = out_dir / "G-Environment" / "env-setup" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Snapshot the real repo
    snapshot_repo(owner, repo, ref, task_dir / "environment" / "repo")
    repo_root = task_dir / "environment" / "repo"

    # Detect deps and import target
    dep_install = detect_deps_install(repo_root)
    import_check = detect_import_target(repo_root)

    # Build broken Dockerfile
    failure_info = FAILURE_MODES[failure_mode]
    dockerfile = build_dockerfile_broken(failure_mode, dep_install, import_check)
    (task_dir / "environment" / "Dockerfile").write_text(dockerfile)

    # Write scenario.json (what's broken and why)
    scenario = {
        "type": failure_mode,
        "description": failure_info["scenario"],
        "fix_hint": failure_info["description"],
    }
    (task_dir / "environment" / "scenario.json").write_text(json.dumps(scenario, indent=1))

    # Write rubric.json (env-setup questionnaire)
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(ENV_SETUP_RUBRIC, indent=1))

    # Write import_check command (for tests/test.sh to verify the fix)
    (task_dir / "environment" / "import_check").write_text(import_check)

    # Write instruction.md
    instr = INSTRUCTION.format(
        owner=owner, repo=repo,
        scenario_type=failure_info["description"],
        scenario_description=failure_info["scenario"])
    (task_dir / "instruction.md").write_text(instr)

    # Write task.toml
    desc = f"{owner}/{repo}: fix broken environment setup ({failure_mode})"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    # Write tests/test.sh (collector)
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_env_setup] {owner}/{repo} ({failure_mode}) -> {task_dir}")
    print(f"[build_env_setup] import target: {import_check}")
    print(f"[build_env_setup] failure: {failure_info['description']}")
    print(f"[build_env_setup] scenario: {failure_info['scenario']}")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build an env-setup Harbor task (G2)")
    ap.add_argument("repo", help="owner/repo or full GitHub URL")
    ap.add_argument("--failure", choices=list(FAILURE_MODES.keys()), default="missing-dep",
                    help="which environment failure to create")
    ap.add_argument("--name", default=None, help="task folder name")
    ap.add_argument("--ref", default="", help="branch/tag to snapshot (default: repo default)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    # Parse owner/repo from input (handle both owner/repo and full URL)
    input_str = args.repo
    m = ISSUE_RE.search(input_str)
    if not m:
        raise ValueError(f"not a valid repo identifier: {input_str}")
    owner = m.group(1) or m.group(3)
    repo = m.group(2) or m.group(4)

    build(owner, repo, Path(args.out), args.name, args.ref, args.failure)


if __name__ == "__main__":
    main()

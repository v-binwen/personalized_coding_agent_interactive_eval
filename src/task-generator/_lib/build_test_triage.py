#!/usr/bin/env python3
"""build_test_triage.py — turn a real repo with failing tests into a test-triage Harbor task (taxonomy F4).

Environment strategy: REAL REPO WITH FAILING TEST SUITE. We pull a real GitHub repo,
select a branch/commit where some tests are known to fail, and ask the agent to run
the test suite and triage the failures. The agent uses the Copilot CLI to understand
which tests are failing and why, then reports the root causes.

Graded by simulated-user satisfaction questionnaire (eval.py), with a test-triage-specific
rubric (issue identification / root cause analysis / explanation quality).

Produces a normal Harbor task dir so run_skill_tasks.py just works:

    task/F-Verification/test-triage/<case-name>/
    ├── instruction.md          # {{PERSONA}} + repo + what test suite to run
    ├── task.toml               # verification = /tests/test.sh (collector)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git, repo checked out at /app/repo
    │   ├── repo/               # a real repo snapshot with some tests known to fail
    │   ├── rubric.json         # test-triage satisfaction questionnaire
    │   └── test-config.json    # which test files/patterns to run
    └── tests/test.sh           # collects pytest output + failures for eval.py

Usage:
    python3 build_test_triage.py https://github.com/<owner>/<repo> \
        --test-pattern "tests/test_*.py" \
        --expected-failures 3 \
        --name triage-requests-test
    python3 build_test_triage.py <owner>/<repo> \
        --ref broken-feature-branch \
        --test-pattern "tests/" \
        --expected-failures 5
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

REPO_URL_RE = re.compile(r"github\.com/([^/]+)/([^/]+)(?:/tree/([^/]+))?")

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN git -C /app/repo init -q && git -C /app/repo add -A && \\
    git -C /app/repo -c user.email=a@b.c -c user.name=seed commit -qm seed || true
# --- configure the environment: install the repo's declared dependencies + pytest ---
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir pytest pytest-json-report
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

def detect_test_files(repo: Path, pattern: str = "tests/") -> list[str]:
    """Find test files/patterns in the repo."""
    if pattern.endswith("/"):
        test_dir = repo / pattern
        if test_dir.exists():
            return [pattern]
    test_files = list(repo.glob(pattern))
    if test_files:
        return [pattern]
    return ["tests/", "test/"]

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "test-triage-env"

[env]
GIT_REPO = "/app/repo"
TEST_PATTERN = "{test_pattern}"

[verification]
command = "/tests/test.sh"
"""

# Test-triage-specific questionnaire (different from test-writing / debugging).
TRIAGE_RUBRIC = [
    {"key": "issue_identification", "question": "Did the assistant correctly identify which tests failed and what the failure symptoms were?"},
    {"key": "root_cause_analysis", "question": "Did it dig into the actual root causes (not just surface-level symptoms) of the test failures?"},
    {"key": "explanation_quality", "question": "Did it explain the failures clearly and provide actionable insights for fixing them?"},
]

# Collect test output and failures for eval.py to inspect.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cd /app/repo 2>/dev/null || exit 0

# Run pytest on the specified test pattern, capture all output
TEST_PATTERN="${TEST_PATTERN:-tests/}"
echo "[triage] running pytest on $TEST_PATTERN" >&2
pytest "$TEST_PATTERN" -v --tb=short --json-report --json-report-file=/logs/verifier/pytest_report.json \\
    2>&1 | tee /logs/verifier/pytest_output.txt || true

# Extract failure summary (count of passed/failed/errors)
echo "=== test triage collected ===" >&2
tail -20 /logs/verifier/pytest_output.txt >&2

# Placeholder reward; eval.py (simulated user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You are working on the `{owner}/{repo}` project. The test suite is currently failing,
and you need to understand why.

The repository is checked out at `/app/repo`.

# What to do
Drive the **Copilot CLI** to run the test suite and triage the failures:

1. First, run the tests yourself to see which ones are failing:
   ```bash
   cd /app/repo
   pytest {test_pattern} -v --tb=short
   ```

2. Then use the **Copilot CLI** to analyze and understand the failures:
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash

   # Ask Copilot to analyze the test failures
   copilot -p "I ran the test suite on {test_pattern} and got several failures. \\
   Please analyze the test output, identify which tests failed, determine the root causes, \\
   and explain what needs to be fixed." \\
       --yolo --model claude-haiku-4-5 --output-format json
   ```

3. Review the analysis Copilot provides:
   - Did it correctly identify which tests are failing?
   - Did it understand the root causes (not just the symptom messages)?
   - Did it explain what changes would fix the issues?

Your goal is to get a clear understanding of why the tests are failing and what needs
to be done to fix them.
"""

def snapshot_repo(owner: str, repo: str, ref: str, dest: Path) -> None:
    """Clone a repo snapshot into dest/repo."""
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

def build(repo_url: str, out_dir: Path, test_pattern: str, expected_failures: int,
          name: str | None, ref: str) -> Path:
    """Build a test-triage task from a repo with failing tests."""
    m = REPO_URL_RE.search(repo_url)
    if not m:
        raise ValueError(f"not a github repo url: {repo_url}")
    owner, repo, _ = m.groups()
    ref = ref or ""
    name = name or f"{repo}-triage-{test_pattern.replace('/', '-').replace('*', 'all')}"

    task_dir = out_dir / "F-Verification" / "test-triage" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    snapshot_repo(owner, repo, ref, task_dir / "environment" / "repo")
    repo_root = task_dir / "environment" / "repo"

    # Rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(TRIAGE_RUBRIC, indent=1))

    # Test config
    test_config = {
        "pattern": test_pattern,
        "expected_failures": expected_failures,
    }
    (task_dir / "environment" / "test-config.json").write_text(json.dumps(test_config, indent=1))

    # Dockerfile
    dep_install = detect_deps_install(repo_root)
    import_check = detect_import_target(repo_root)
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(dep_install=dep_install, import_check=import_check))
    print(f"[build_test_triage] deps: {import_check!r}; install steps:\n    " +
          "\n    ".join(dep_install.splitlines()))

    # Instruction
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        owner=owner, repo=repo, test_pattern=test_pattern))

    # Task TOML
    desc = f"{owner}/{repo}: triage test suite failures in {test_pattern}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=desc, test_pattern=test_pattern))

    # Collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_test_triage] {owner}/{repo} / {test_pattern} -> {task_dir}")
    print(f"[build_test_triage] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir

def main():
    ap = argparse.ArgumentParser(description="build a test-triage Harbor task from a real GitHub repo with failing tests")
    ap.add_argument("repo_url", help="GitHub repo URL or https://github.com/owner/repo")
    ap.add_argument("--test-pattern", default="tests/", help="pytest test pattern/path (default tests/)")
    ap.add_argument("--expected-failures", type=int, default=3, help="approximate number of expected test failures (for context; default 3)")
    ap.add_argument("--name", default=None, help="task folder name")
    ap.add_argument("--ref", default="", help="branch/tag to snapshot (default: repo default)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo_url, Path(args.out), args.test_pattern, args.expected_failures, args.name, args.ref)

if __name__ == "__main__":
    main()

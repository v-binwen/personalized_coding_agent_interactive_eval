#!/usr/bin/env python3
"""build_unit_tests.py — turn a real repo module into a test-writing Harbor task (taxonomy F1).

Environment strategy: REAL REPO WITH PARTIAL TEST COVERAGE. We pull a real GitHub repo,
identify a module with incomplete test coverage, and ask the agent to write unit tests to
improve it. The agent uses the Copilot CLI to generate tests, then the verifier checks:
  - Did the agent write tests that actually run (pytest/unittest)?
  - What's the new coverage level after the tests?
  - Are the tests meaningful (not placeholder)?

Graded by simulated-user satisfaction questionnaire (eval.py), with a test-writing-specific
rubric (coverage goal hit / quality of tests / maintainability).

Produces a normal Harbor task dir so run_persona just works:

    task/F-Verification/<repo>-<module>/
    ├── instruction.md          # {{PERSONA}} + module + coverage target
    ├── task.toml               # verification = /tests/test.sh
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git, repo checked out at /app/repo
    │   ├── repo/               # a SHALLOW snapshot of the real repo
    │   ├── coverage_config.ini # pytest.ini or pyproject.toml snippet for coverage
    │   └── rubric.json         # test-writing satisfaction questionnaire
    └── tests/test.sh           # collects the agent's new tests + coverage report

Usage:
    python3 build_unit_tests.py https://github.com/<owner>/<repo> --module <module> --target-coverage 80
    python3 build_unit_tests.py https://github.com/<owner>/<repo> --module myapp.service --target-coverage 75 --name test-service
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
# --- configure the environment: install the repo's declared dependencies + pytest + coverage ---
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir pytest pytest-cov coverage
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
image = "unit-test-env"

[env]
GIT_REPO = "/app/repo"
TARGET_MODULE = "{target_module}"
TARGET_COVERAGE = "{target_coverage}"

[verification]
command = "/tests/test.sh"
"""

# Test-writing-specific questionnaire (different from debug/Q&A).
TEST_RUBRIC = [
    {"key": "coverage", "question": "Did the assistant write tests that achieved or approached the coverage target?"},
    {"key": "quality", "question": "Are the tests meaningful (testing real behavior) or just placeholder/trivial?"},
    {"key": "maintainability", "question": "Are the tests well-organized, readable, and easy to understand?"},
]

# Collect coverage data and diffs for eval.py to inspect.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cd /app/repo 2>/dev/null || exit 0

# Snapshot the agent's new/modified test files (any *test*.py written by the agent)
find . -name "*test*.py" -mmin -120 -type f 2>/dev/null > /logs/verifier/new_tests.txt || true

# Run pytest with coverage on the target module
MODULE_NAME=$(echo "$TARGET_MODULE" | sed 's/\\./ /g' | awk '{print $1}')
pytest --cov="$MODULE_NAME" --cov-report=term --cov-report=json:/logs/verifier/coverage.json \\
    -v 2>&1 | tee /logs/verifier/pytest_output.txt || true

# Git diff to show what tests were added
git add -A 2>/dev/null && \\
  git -c user.email=a@b.c -c user.name=judge diff --cached HEAD > /logs/verifier/diff.patch 2>/dev/null || true

echo "=== test coverage collected ==="; cat /logs/verifier/coverage.json 2>/dev/null | grep -o '"percent_covered":[^,]*' || echo "(no coverage data)"

# Placeholder reward; eval.py (simulated user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You are working on the `{owner}/{repo}` project. The module **`{target_module}`** currently
has incomplete test coverage (current: ~{current_coverage}%), and you want to improve it to
at least **{target_coverage}%** coverage.

The repository is checked out at `/app/repo`.

# What to do
Drive the **Copilot CLI** to write unit tests for the `{target_module}` module. Write tests that:
1. Cover the main functions/classes in the module (aim for ~{target_coverage}% line coverage)
2. Test both happy path and error cases
3. Are clear and maintainable (not placeholder/trivial)

Use the Copilot CLI in the shell:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/repo

# Ask Copilot to write tests for your target module
copilot -p "Write comprehensive unit tests for {target_module} to reach {target_coverage}% coverage. Include tests for both normal cases and edge cases. Use pytest." \\
    --yolo --model claude-haiku-4-5 --output-format json
```

After you ask Copilot to write the tests, review what it produces:
- Check that the tests actually run (pytest)
- Verify the coverage goal was met or approached
- Assess whether the tests are meaningful or just placeholder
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

def estimate_current_coverage(repo: Path, target_module: str) -> int:
    """Try to estimate current coverage of the target module (best-effort)."""
    # Simple heuristic: count existing test files
    test_files = list(repo.glob("**/test_*.py")) + list(repo.glob("**/tests.py"))
    if not test_files:
        return 30  # assume low coverage if no tests
    # Very rough: more test files -> probably more coverage
    return min(60, 30 + len(test_files) * 5)

def build(repo_url: str, out_dir: Path, target_module: str, target_coverage: int,
          name: str | None, ref: str) -> Path:
    """Build a unit-test task from a repo + module spec."""
    m = REPO_URL_RE.search(repo_url)
    if not m:
        raise ValueError(f"not a github repo url: {repo_url}")
    owner, repo, _ = m.groups()
    ref = ref or ""
    name = name or f"{repo}-test-{target_module.replace('.', '-')}"

    task_dir = out_dir / "F-Verification" / "write-unit-tests" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    snapshot_repo(owner, repo, ref, task_dir / "environment" / "repo")
    repo_root = task_dir / "environment" / "repo"

    # Estimate current coverage
    current_coverage = estimate_current_coverage(repo_root, target_module)

    # Rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(TEST_RUBRIC, indent=1))

    # Dockerfile
    dep_install = detect_deps_install(repo_root)
    import_check = detect_import_target(repo_root)
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(dep_install=dep_install, import_check=import_check))
    print(f"[build_unit_tests] deps: {import_check!r}; install steps:\n    " +
          "\n    ".join(dep_install.splitlines()))

    # Instruction
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        owner=owner, repo=repo, target_module=target_module,
        target_coverage=target_coverage, current_coverage=current_coverage))

    # Task TOML
    desc = f"{owner}/{repo}: write tests for {target_module} to {target_coverage}% coverage"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=desc, target_module=target_module, target_coverage=target_coverage))

    # Collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_unit_tests] {owner}/{repo} / {target_module} -> {task_dir}")
    print(f"[build_unit_tests] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir

def main():
    ap = argparse.ArgumentParser(description="build a test-writing Harbor task from a real GitHub repo + module")
    ap.add_argument("repo_url", help="GitHub repo URL or https://github.com/owner/repo")
    ap.add_argument("--module", required=True, help="target module to write tests for (e.g., myapp.service)")
    ap.add_argument("--target-coverage", type=int, default=80, help="coverage target (default 80)")
    ap.add_argument("--name", default=None, help="task folder name")
    ap.add_argument("--ref", default="", help="branch/tag to snapshot (default: repo default)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo_url, Path(args.out), args.module, args.target_coverage, args.name, args.ref)

if __name__ == "__main__":
    main()

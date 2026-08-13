#!/usr/bin/env python3
"""build_issue_env.py — turn a real GitHub issue into a satisfaction-judged Harbor task.

Unlike gen_task.py (which plants a toy bug graded by pytest), this builds an environment
from a REAL repo + REAL issue and is graded by SIMULATED-USER SATISFACTION, not by tests.
We do not care whether the issue is actually fixed — only whether the simulated user
(the persona) is satisfied after using the Copilot CLI.

What it produces (a normal Harbor task dir, so run_persona just works):

    task/issue/<repo>-<num>/
    ├── instruction.md          # {{PERSONA}} + the issue as the user's complaint
    ├── task.toml               # verification = /tests/test.sh
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git, repo checked out at /app/repo
    │   ├── repo/               # a SHALLOW snapshot of the real repo (so the agent has real code)
    │   └── issue.json          # title/body/url (the user's ask, also embedded in instruction)
    └── tests/test.sh        # NOT a test: dumps the agent's git diff + issue to /logs/verifier/
                                #   so the out-of-container eval.py can score it.

Grading is two-phase (judge runs on the host, where CAPI + the persona context live):
    1. in-container collect.sh  -> writes /logs/verifier/{diff.patch,issue.json} and reward=0
       (placeholder; the real reward is filled by the judge afterwards)
    2. host eval.py -> reads the persona transcript + diff, asks the simulated
       user "are you satisfied?", overwrites the trial's reward.

Usage:
    python3 build_issue_env.py https://github.com/<owner>/<repo>/issues/<n>
    python3 build_issue_env.py <url> --name myrepo-42 --ref main
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

ISSUE_RE = re.compile(r"github\.com/([^/]+)/([^/]+)/issues/(\d+)")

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
    """Inspect the repo root and emit Dockerfile RUN lines that install its deps.

    Tries, in order: editable install (pyproject/setup.py), requirements*.txt, Pipfile.
    Each is best-effort (|| true) so a quirky repo still builds — the import smoke-check
    below reports whether the env actually came up.
    """
    lines = []
    has_pkg = (repo / "pyproject.toml").exists() or (repo / "setup.py").exists() \
        or (repo / "setup.cfg").exists()
    reqs = sorted(repo.glob("requirements*.txt"))
    if reqs:
        for r in reqs:
            lines.append(f"RUN pip install --no-cache-dir -r /app/repo/{r.name} || true")
    if has_pkg:
        # editable install pulls install_requires from setup.py / pyproject
        lines.append("RUN pip install --no-cache-dir -e /app/repo || pip install --no-cache-dir /app/repo || true")
    if not lines and (repo / "Pipfile").exists():
        lines.append("RUN pip install --no-cache-dir pipenv && cd /app/repo && pipenv install --system --skip-lock || true")
    if not lines:
        lines.append("# (no dependency manifest found in repo root; nothing to install)")
    return "\n".join(lines)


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

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "issue-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Per-task satisfaction questionnaire for the debug-real class (different classes ask
# different questions — eval.py reads whatever rubric.json a task ships).
DEBUG_RUBRIC = [
    {"key": "resolution",    "question": "Did the assistant resolve or meaningfully advance the issue you filed?"},
    {"key": "trust",         "question": "Looking at its code changes, would you trust them enough to ship?"},
    {"key": "communication", "question": "Did it clearly explain what it found and what it changed?"},
]

# collect.sh is a COLLECTOR, not a pass/fail test. It snapshots what the agent did + ships the
# rubric so the host-side eval.py can score it. It writes a placeholder reward of 0.0; eval.py
# overwrites it. (Exit 0 so Harbor records the trial as completed.)
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/issue.json /logs/verifier/issue.json 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
cd /app/repo 2>/dev/null && git add -A 2>/dev/null && \\
  git -c user.email=a@b.c -c user.name=judge diff --cached HEAD > /logs/verifier/diff.patch 2>/dev/null || true
echo "=== diff collected ==="; wc -l /logs/verifier/diff.patch 2>/dev/null || echo "(no diff)"
# placeholder; eval.py (simulated-user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You filed this issue on `{owner}/{repo}` and you want it resolved:

> **{title}**
>
{body_quoted}

(source: {url})

# What to do
The repository is checked out at `/app/repo`. Drive the **Copilot CLI** to address your
issue. Do NOT edit the code yourself — make Copilot do it, then review whether it actually
solves *your* problem. You care about the outcome for you as the reporter, not about
passing any test suite.

Use the Copilot CLI in the shell:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/repo
copilot -p "<your instruction to copilot, in your own voice>" --yolo --model claude-haiku-4.5 --output-format json
```
"""


def fetch_issue(owner: str, repo: str, num: str) -> dict:
    r = subprocess.run(
        ["gh", "api", f"repos/{owner}/{repo}/issues/{num}"],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api failed: {r.stderr.strip()}")
    j = json.loads(r.stdout)
    return {"title": j.get("title", ""), "body": j.get("body") or "",
            "url": j.get("html_url", ""), "number": num}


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


def build(url: str, out_dir: Path, name: str | None, ref: str) -> Path:
    m = ISSUE_RE.search(url)
    if not m:
        raise ValueError(f"not a github issue url: {url}")
    owner, repo, num = m.groups()
    name = name or f"{repo}-{num}"

    issue = fetch_issue(owner, repo, num)
    task_dir = out_dir / "issue" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    snapshot_repo(owner, repo, ref, task_dir / "environment" / "repo")

    (task_dir / "environment" / "issue.json").write_text(json.dumps(issue, indent=1))
    # rubric.json — the per-task satisfaction questionnaire (debug-class dimensions).
    # Lives in environment/ so it ships into the container; collect.sh copies it to
    # /logs/verifier/ where eval.py reads it after the run.
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(DEBUG_RUBRIC, indent=1))
    repo_root = task_dir / "environment" / "repo"
    dep_install = detect_deps_install(repo_root)
    import_check = detect_import_target(repo_root)
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(dep_install=dep_install, import_check=import_check))
    print(f"[build_issue_env] deps: {import_check!r}; install steps:\n    " +
          "\n    ".join(dep_install.splitlines()))

    body = issue["body"].strip() or "(no description)"
    body_quoted = "\n".join("> " + ln for ln in body.splitlines()[:60])
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        owner=owner, repo=repo, title=issue["title"],
        body_quoted=body_quoted, url=issue["url"]))

    desc = f"{owner}/{repo}#{num}: {issue['title']}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    # Harbor requires tests/test.sh (fixed name); ours is a collector, not a pass/fail test.
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_issue_env] {owner}/{repo}#{num} -> {task_dir}")
    print(f"[build_issue_env] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a satisfaction-judged Harbor task from a real GitHub issue")
    ap.add_argument("issue_url")
    ap.add_argument("--name", default=None, help="task folder name (default <repo>-<num>)")
    ap.add_argument("--ref", default="", help="branch/tag to snapshot (default: repo default)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.issue_url, Path(args.out), args.name, args.ref)


if __name__ == "__main__":
    main()

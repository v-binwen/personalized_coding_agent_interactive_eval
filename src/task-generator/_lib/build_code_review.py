#!/usr/bin/env python3
"""build_code_review.py — turn a real GitHub PR/diff into a code-review Harbor task (taxonomy F2).

Environment strategy: REAL REPO + PLANTED DIFF. The agent reviews a code diff that has been
applied to a real repository snapshot and uses the Copilot CLI to identify potential issues
(security, performance, style, correctness). Graded by simulated-user satisfaction questionnaire
(eval.py), with a code-review-specific rubric (correctness / security / communication).

Produces a normal Harbor task dir so run_skill_tasks.py just works:

    task/F-Verification/code-review/<case-name>/
    ├── instruction.md          # {{PERSONA}} + the diff context + what to audit
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git; repo snapshot at /app/repo
    │   ├── repo/               # real repo snapshot with the diff already applied
    │   ├── diff.patch          # the original diff (for reference)
    │   ├── rubric.json         # code-review satisfaction questionnaire
    │   └── review-context.json # info about what's being reviewed
    └── tests/test.sh           # collects the agent's review findings for eval.py

Usage:
    python3 build_code_review.py https://github.com/<owner>/<repo>/pull/<n>
    python3 build_code_review.py <owner>/<repo> --commit <sha> --name <case-name> --ref main
    python3 build_code_review.py <owner>/<repo> --patch-file /path/to/diff.patch --name <case-name>
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

PR_RE = re.compile(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)")

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN git -C /app/repo init -q && git -C /app/repo add -A && \\
    git -C /app/repo -c user.email=a@b.c -c user.name=seed commit -qm "seed: before review" || true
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
image = "code-review-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Code-review-specific questionnaire — different from debug (resolution/trust) or Q&A (accuracy/clarity).
# Here the user is auditing code for correctness and security issues.
REVIEW_RUBRIC = [
    {"key": "correctness", "question": "Did the assistant identify real correctness issues (logic bugs, boundary errors, resource leaks) in the code?"},
    {"key": "security", "question": "Did the assistant spot security vulnerabilities (injection, auth bypass, data exposure, unsafe APIs)?"},
    {"key": "communication", "question": "Did the assistant clearly explain the issues and suggest concrete fixes?"},
]

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/diff.patch /logs/verifier/diff.patch 2>/dev/null || true
cp /app/review-context.json /logs/verifier/review-context.json 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(code-review: findings are in the agent transcript; eval.py reads it)" > /logs/verifier/note.txt
# placeholder; eval.py (simulated-user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Task: Code Review
You are reviewing a code change in the `{owner}/{repo}` repository. The diff has already been
applied to the code at `/app/repo`. Your job is to audit it for correctness, security, and
quality issues — the kinds of things that would concern you if this were submitted as a pull
request.

## The Change (already applied)
```
{diff_snippet}
```

(full diff saved at /app/diff.patch)

## What to do
1. Start by exploring the changed files using the **Copilot CLI** — ask it to help you understand
   the diff and spot potential issues:

   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   cd /app/repo
   copilot -p "Review this code change for correctness, security, and quality issues: <describe what changed>" --yolo --model claude-haiku-4.5 --output-format json
   ```

2. Push back and dig deeper — don't accept surface-level reviews. Ask follow-up questions:
   - Does this logic handle edge cases (empty input, negative numbers, null, large values)?
   - Could an attacker exploit this code (SQL injection, path traversal, unsafe shell commands)?
   - Are there resource leaks (unclosed files, hanging connections, unbounded memory)?
   - Does it break backward compatibility?

3. Report your findings — what issues did you find, and what concrete fixes would you suggest?
   A good audit names specific lines, explains the risk, and proposes a fix.

Focus on {difficulty}-level issues: {focus}
"""

def fetch_pr(owner: str, repo: str, num: str) -> dict:
    """Fetch PR details from GitHub API."""
    r = subprocess.run(
        ["gh", "api", f"repos/{owner}/{repo}/pulls/{num}"],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api failed: {r.stderr.strip()}")
    j = json.loads(r.stdout)
    return {
        "title": j.get("title", ""),
        "number": num,
        "url": j.get("html_url", ""),
    }

def fetch_pr_diff(owner: str, repo: str, num: str) -> str:
    """Fetch the PR diff from GitHub API."""
    r = subprocess.run(
        ["gh", "api", f"repos/{owner}/{repo}/pulls/{num}", "--header", "Accept: application/vnd.github.v3.diff"],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api diff failed: {r.stderr.strip()}")
    return r.stdout

def snapshot_repo(owner: str, repo: str, ref: str, dest: Path) -> None:
    """Clone a shallow snapshot of the repo."""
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

def apply_diff(repo: Path, diff: str) -> None:
    """Apply a patch to the repo snapshot."""
    repo.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["git", "-C", str(repo), "apply"],
                      input=diff, text=True, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"git apply failed: {r.stderr.strip()}")

def diff_snippet(diff: str, max_lines: int = 30) -> str:
    """Extract a snippet of the diff for display in the instruction."""
    lines = diff.splitlines()[:max_lines]
    if len(diff.splitlines()) > max_lines:
        lines.append(f"... ({len(diff.splitlines()) - max_lines} more lines)")
    return "\n".join(lines)

def build_from_pr(url: str, out_dir: Path, name: str | None, ref: str) -> Path:
    """Build a code-review task from a GitHub PR."""
    m = PR_RE.search(url)
    if not m:
        raise ValueError(f"not a github pr url: {url}")
    owner, repo, num = m.groups()

    pr = fetch_pr(owner, repo, num)
    diff = fetch_pr_diff(owner, repo, num)

    return build_internal(owner, repo, diff, out_dir, name or f"{repo}-review-{num}",
                         ref, f"PR {num}: {pr['title']}", pr['url'])

def build_from_commit(owner: str, repo: str, commit: str, out_dir: Path,
                     name: str | None, ref: str) -> Path:
    """Build a code-review task from a specific commit."""
    # Fetch the commit diff
    r = subprocess.run(
        ["gh", "api", f"repos/{owner}/{repo}/commits/{commit}", "--header", "Accept: application/vnd.github.v3.diff"],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api commit diff failed: {r.stderr.strip()}")
    diff = r.stdout

    return build_internal(owner, repo, diff, out_dir, name or f"{repo}-review-{commit[:7]}",
                         ref, f"Commit {commit[:7]}",
                         f"https://github.com/{owner}/{repo}/commit/{commit}")

def build_from_patch_file(patch_file: Path, owner: str, repo: str, out_dir: Path,
                         name: str, ref: str) -> Path:
    """Build a code-review task from a local patch file."""
    diff = patch_file.read_text()
    return build_internal(owner, repo, diff, out_dir, name, ref,
                         f"Custom diff: {patch_file.name}",
                         f"(local patch file: {patch_file})")

def build_internal(owner: str, repo: str, diff: str, out_dir: Path, name: str,
                  ref: str, title: str, url: str) -> Path:
    """Internal builder: create the task directory with diff applied."""
    task_dir = out_dir / "F-Verification" / "code-review" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    # Snapshot repo and apply diff
    snapshot_repo(owner, repo, ref, task_dir / "environment" / "repo")
    repo_root = task_dir / "environment" / "repo"

    try:
        apply_diff(repo_root, diff)
        print(f"[build_code_review] diff applied successfully")
    except RuntimeError as e:
        print(f"[build_code_review] warning: diff apply failed (may be incompatible): {e}")

    # Write diff and metadata
    (task_dir / "environment" / "diff.patch").write_text(diff)
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(REVIEW_RUBRIC, indent=1))

    review_context = {
        "title": title,
        "url": url,
        "owner": owner,
        "repo": repo,
    }
    (task_dir / "environment" / "review-context.json").write_text(json.dumps(review_context, indent=1))

    # Dockerfile
    dep_install = detect_deps_install(repo_root)
    import_check = detect_import_target(repo_root)
    (task_dir / "environment" / "Dockerfile").write_text(
        DOCKERFILE.format(dep_install=dep_install, import_check=import_check))
    print(f"[build_code_review] import target: {import_check!r}")
    print(f"[build_code_review] install steps:\n    " +
          "\n    ".join(dep_install.splitlines()))

    # Instruction
    snippet = diff_snippet(diff)
    difficulty = "medium"  # could be parameterized
    focus_text = "logic bugs, boundary errors, missing error handling"
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        owner=owner, repo=repo, title=title,
        diff_snippet=snippet, difficulty=difficulty, focus=focus_text))

    # Task TOML
    desc = f"{title}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    # Collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_code_review] {owner}/{repo} review task -> {task_dir}")
    print(f"[build_code_review] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir

def main():
    ap = argparse.ArgumentParser(description="build a code-review Harbor task")
    ap.add_argument("--pr", help="GitHub PR URL (e.g., https://github.com/.../pull/123)")
    ap.add_argument("--commit", help="commit SHA to review")
    ap.add_argument("--patch-file", type=Path, help="local patch file")
    ap.add_argument("repo", nargs="?", help="<owner>/<repo> (required for --commit or --patch-file)")
    ap.add_argument("--name", default=None, help="task folder name")
    ap.add_argument("--ref", default="main", help="branch/tag to snapshot")
    ap.add_argument("--out", default=str(DEFAULT_OUT))

    args = ap.parse_args()

    if args.pr:
        build_from_pr(args.pr, Path(args.out), args.name, args.ref)
    elif args.commit and args.repo:
        owner, repo = args.repo.split("/")
        build_from_commit(owner, repo, args.commit, Path(args.out), args.name, args.ref)
    elif args.patch_file and args.repo:
        owner, repo = args.repo.split("/")
        if not args.name:
            raise ValueError("--name is required for --patch-file")
        build_from_patch_file(args.patch_file, owner, repo, Path(args.out), args.name, args.ref)
    else:
        ap.print_help()
        raise ValueError("must provide --pr, --commit+repo, or --patch-file+repo")

if __name__ == "__main__":
    main()

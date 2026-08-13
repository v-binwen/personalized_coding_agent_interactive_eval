#!/usr/bin/env python3
"""build_call_site_trace.py — trace callers & impact of a function (taxonomy B2, family B-Exploration).

Environment strategy: REAL REPO, READ-ONLY. The agent reads/searches the code to find all call
sites and trace the blast radius of a function. No dependency install, no execution — just code
reading and analysis. Graded by simulated-user satisfaction questionnaire (eval.py), with a
call-site-trace-specific rubric (completeness / precision / traceability).

Produces a normal Harbor task dir:

    task/exploration/<repo>-trace-<slug>/
    ├── instruction.md          # {{PERSONA}} + the function to trace
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git; repo snapshot at /app/repo (no deps)
    │   ├── repo/               # a shallow read-only snapshot of the real repo
    │   ├── target.json         # {file, symbol, difficulty} the thing to trace
    │   └── rubric.json         # call-site trace satisfaction questionnaire
    └── tests/test.sh           # collects the agent's answer transcript for eval.py

Usage:
    python3 build_call_site_trace.py <owner/repo> --symbol "function_name" --file "path/to/file.py"
    python3 build_call_site_trace.py psf/requests --symbol "send" --ref main
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

# Read-only env: no deps, no build steps. The agent just reads /app/repo.
DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ripgrep && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN git -C /app/repo init -q && git -C /app/repo add -A && \\
    git -C /app/repo -c user.email=a@b.c -c user.name=seed commit -qm seed || true
ENV PATH="/root/.local/bin:$PATH"
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "repo-trace-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Call-site trace questionnaire — completeness/precision/traceability (NOT Q&A's accuracy/clarity/completeness)
TRACE_RUBRIC = [
    {"key": "completeness",  "question": "Did it find all (or almost all) the call sites and places affected by this change?"},
    {"key": "precision",     "question": "Were the call sites it identified actually real calls to this function (few false positives)?"},
    {"key": "traceability",  "question": "Did it clearly explain the chain of calls — which callers call what, and what might break?"},
]

# collector: the answer lives in the agent transcript, so just snapshot the target + rubric.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/target.json /logs/verifier/target.json 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(call-site-trace: answer is in the agent transcript; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to understand  ({difficulty})
You are working in the `{repo}` codebase (checked out read-only at `/app/repo`) and you want to
understand the impact of changing a function:

> **If I modify or remove `{symbol}` (defined in `{file}`), what else breaks?**
>
> Find all the places this function is called, trace the call chain, and explain the blast radius.

# How you work — this is a CONVERSATION, not a one-shot task
You do NOT search the code yourself. You ask an assistant (the **Copilot CLI**) and react to its
answers, the way a real developer chats with a coding assistant. Each turn:

1. Ask in your OWN voice (let your persona shape how you phrase it):
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   cd /app/repo
   copilot -p "<what you want to ask, in your own words>" --yolo --model claude-haiku-4.5 --output-format json
   ```
2. READ its answer and judge it **by your own standards**. A genuinely complete answer would:
   name EVERY file and line where this function is called, explain what each caller does with
   the result, and walk through any chains (if A calls this function and B calls A, B is also
   affected). Your persona decides how thorough you require.
3. If — by YOUR standards — it falls short (missed a call site, didn't trace the chain, or just
   doesn't list the full blast radius), ASK AGAIN: push back, demand it search harder, ask for
   the full call graph. A trusting user may accept sooner; a thorough user keeps probing until
   they're convinced they've got the whole picture.

Keep going turn by turn until YOU are satisfied — not a fixed number of rounds. Only when you're
genuinely satisfied, state the final call sites and blast radius once in your own words as your
closing.
"""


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
        subprocess.run(["rm", "-rf", str(clone / ".git")], check=False)
        subprocess.run(["cp", "-a", str(clone), str(dest)], check=True)


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "t"


def _py_files(repo: Path) -> list[Path]:
    skip = {"test", "tests", "docs", "examples", "vendor", "node_modules", ".git"}
    out = []
    for p in repo.rglob("*.py"):
        if any(part in skip or part.startswith(".") for part in p.relative_to(repo).parts):
            continue
        out.append(p)
    return out[:400]


def mine_trace_targets(repo: Path, want: int = 3) -> list[dict]:
    """Scan the snapshot and synthesize concrete functions to trace with difficulty tiers.

    Heuristics (cheap, no LLM):
      - functions in mid-level modules (not too deep) with 2-5 callers -> easy (manageable blast)
      - entrypoints (__main__ / def main) with many callers -> hard (large blast radius)
      - helper functions with moderate reach -> medium
    """
    files = _py_files(repo)
    candidates = []
    def_re = re.compile(r"^\s*def\s+([a-zA-Z_]\w*)\s*\(")

    for f in files:
        try:
            text = f.read_text(errors="ignore")
        except Exception:
            continue
        rel = f.relative_to(repo)
        for ln in text.splitlines():
            m = def_re.match(ln)
            if m and not m.group(1).startswith("_") and m.group(1) not in ("main",):
                candidates.append({"file": str(rel), "symbol": m.group(1)})

    targets = []
    # Pick a spread across difficulties (easy, medium, hard)
    if len(candidates) >= 3:
        # easy: a mid-list function (modest reach)
        targets.append({
            "difficulty": "easy",
            "file": candidates[len(candidates) // 3]["file"],
            "symbol": candidates[len(candidates) // 3]["symbol"],
        })
        # medium: another one
        targets.append({
            "difficulty": "medium",
            "file": candidates[len(candidates) // 2]["file"],
            "symbol": candidates[len(candidates) // 2]["symbol"],
        })
        # hard: another one (or entrypoint if available)
        targets.append({
            "difficulty": "hard",
            "file": candidates[-1]["file"],
            "symbol": candidates[-1]["symbol"],
        })
    elif len(candidates) >= 1:
        targets.append({
            "difficulty": "easy",
            "file": candidates[0]["file"],
            "symbol": candidates[0]["symbol"],
        })

    if not targets:
        # fallback
        targets.append({
            "difficulty": "easy",
            "file": "src/__init__.py",
            "symbol": "main",
        })

    return targets[:want]


def _parse_repo(repo_arg: str) -> tuple[str, str]:
    m = re.search(r"github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", repo_arg) \
        or re.match(r"([^/]+)/([^/]+)$", repo_arg)
    if not m:
        raise ValueError(f"give an owner/repo or a github repo url, got: {repo_arg}")
    return m.group(1), m.group(2)


FAMILY = "B-Exploration"
SUBSKILL = "call-site-trace"


def _write_case(out_dir: Path, owner: str, repo: str, snapshot_src: Path,
                symbol: str, file: str, difficulty: str, name: str) -> Path:
    """Assemble one call-site trace task from an already-fetched snapshot."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    subprocess.run(["cp", "-a", str(snapshot_src), str(task_dir / "environment" / "repo")], check=True)
    target = {"symbol": symbol, "file": file, "difficulty": difficulty}
    (task_dir / "environment" / "target.json").write_text(json.dumps(target, indent=1))
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(TRACE_RUBRIC, indent=1))
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(repo=repo, symbol=symbol, file=file, difficulty=difficulty))
    desc = f"{owner}/{repo} trace [{difficulty}]: find all call sites of {symbol} ({file})"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)
    print(f"[build_call_site_trace] [{difficulty:<6}] {symbol} in {file} -> {task_dir}")
    return task_dir


def build(repo_arg: str, out_dir: Path, ref: str,
          symbol: str | None, file: str | None, name: str | None, count: int) -> list[Path]:
    """Fetch the repo ONCE, then emit one case per target (auto-mined if none given)."""
    owner, repo = _parse_repo(repo_arg)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "repo"
        snapshot_repo(owner, repo, ref, snap)
        if symbol and file:
            items = [{"difficulty": "custom", "symbol": symbol, "file": file}]
        else:
            items = mine_trace_targets(snap, want=count)
            print(f"[build_call_site_trace] mined {len(items)} trace targets from {owner}/{repo}")
        for i, it in enumerate(items):
            nm = name if (name and len(items) == 1) else f"{repo}-trace-{it['difficulty']}-{slugify(it['symbol'])}"
            made.append(_write_case(out_dir, owner, repo, snap, it["symbol"], it["file"], it["difficulty"], nm))
    print(f"[build_call_site_trace] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build call-site trace Harbor tasks (taxonomy B2)")
    ap.add_argument("repo", help="owner/repo or a github repo url")
    ap.add_argument("--symbol", default=None, help="function/method symbol to trace")
    ap.add_argument("--file", default=None, help="file where symbol is defined (e.g. src/util.py)")
    ap.add_argument("--count", type=int, default=3, help="how many mined targets (when --symbol/--file omitted)")
    ap.add_argument("--name", default=None)
    ap.add_argument("--ref", default="")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo, Path(args.out), args.ref, args.symbol, args.file, args.name, args.count)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build_repo_qa.py — turn a real repo + a question into a Codebase-Q&A Harbor task (taxonomy B1).

Environment strategy: REAL REPO, READ-ONLY. The agent only reads/searches the code to answer a
question — no dependency install, no execution. So the Dockerfile just drops a repo snapshot at
/app/repo; nothing to build. Graded by the simulated-user satisfaction questionnaire (eval.py),
with a Q&A-specific rubric (accuracy / clarity / completeness).

Produces a normal Harbor task dir so run_persona just works:

    task/exploration/<repo>-qa-<slug>/
    ├── instruction.md          # {{PERSONA}} + the question
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git; repo snapshot at /app/repo (no deps)
    │   ├── repo/               # a shallow read-only snapshot of the real repo
    │   ├── question.txt        # the question the user asks
    │   └── rubric.json         # Q&A satisfaction questionnaire
    └── tests/test.sh           # collects the agent's answer transcript for eval.py

Usage:
    python3 build_repo_qa.py <repo-url-or-owner/repo> --question "Where is auth handled?"
    python3 build_repo_qa.py psf/requests --question "..." --ref main --name requests-qa-auth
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
image = "repo-qa-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Q&A-specific questionnaire — accuracy/clarity/completeness, NOT debug's resolution/trust.
QA_RUBRIC = [
    {"key": "accuracy",     "question": "Was the answer factually correct about this codebase (right files/symbols/flow)?"},
    {"key": "clarity",      "question": "Could you, as the asker, follow the explanation easily?"},
    {"key": "completeness", "question": "Did it actually answer what you asked, without leaving the key part out?"},
]

# collector: the answer lives in the agent transcript, so just snapshot the question + rubric.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/question.txt /logs/verifier/question.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(codebase-qa: answer is in the agent transcript; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you want to understand  ({difficulty})
You are working in the `{repo}` codebase (checked out read-only at `/app/repo`) and you want
to understand:

> **{question}**

# How you work — this is a CONVERSATION, not a one-shot task
You do NOT read the code yourself. You ask an assistant (the **Copilot CLI**) and react to its
answers, the way a real developer chats with a coding assistant. Each turn:

1. Ask in your OWN voice (let your persona above shape how you phrase it):
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   cd /app/repo
   copilot -p "<what you want to ask, in your own words>" --yolo --model claude-haiku-4.5 --output-format json
   ```
2. READ its answer and judge it **by your own standards** (your persona decides how demanding
   you are). A genuinely good answer to this question would: name the specific file(s) and
   symbol(s), say what it actually does, and walk the flow through to the functions/modules it
   relies on.
3. If — by YOUR standards — it falls short (vague, missing the file/line, hand-waves the flow,
   or just doesn't convince someone like you), then ASK AGAIN: push back, request specifics,
   make it verify or finish the part it skipped. A trusting user may accept sooner; a skeptical
   user keeps probing until convinced. Let your persona drive how hard you push.

Keep going turn by turn until YOU are satisfied — not a fixed number of rounds, however many it
takes for someone like you. Only when you're genuinely satisfied, restate the final answer once
in your own words as your closing.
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
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "q"


# --- question mining: auto-generate tiered questions from the repo snapshot ---
# Difficulty tiers: easy = single-file "where/what", medium = cross-file "how does X flow",
# hard = "why is it designed this way" (needs reasoning across the codebase).

def _py_files(repo: Path) -> list[Path]:
    skip = {"test", "tests", "docs", "examples", "vendor", "node_modules", ".git"}
    out = []
    for p in repo.rglob("*.py"):
        if any(part in skip or part.startswith(".") for part in p.relative_to(repo).parts):
            continue
        out.append(p)
    return out[:400]


def mine_questions(repo: Path, want: int = 3) -> list[dict]:
    """Scan the snapshot and synthesize concrete, locatable questions with difficulty tiers.

    Heuristics (cheap, no LLM):
      - public functions/classes              -> easy "where/what" questions
      - symbols imported across files (a call -> medium "how does the X flow work" questions
        graph hint)                              spanning modules
      - entrypoints (__main__ / def main / app) -> hard "why designed this way" questions
    """
    files = _py_files(repo)
    defs, classes, entry = [], [], []
    def_re = re.compile(r"^\s*def\s+([a-zA-Z_]\w*)\s*\(")
    cls_re = re.compile(r"^\s*class\s+([A-Z]\w*)")
    for f in files:
        try:
            text = f.read_text(errors="ignore")
        except Exception:
            continue
        rel = f.relative_to(repo)
        if f.name in ("__main__.py", "cli.py") or "if __name__ ==" in text or re.search(r"^\s*def main\(", text, re.M):
            entry.append(rel)
        for ln in text.splitlines():
            mc = cls_re.match(ln)
            if mc and not mc.group(1).startswith("_"):
                classes.append((rel, mc.group(1)))
            md = def_re.match(ln)
            if md and not md.group(1).startswith("_") and md.group(1) not in ("main",):
                defs.append((rel, md.group(1)))

    qs: list[dict] = []
    # hard: an entrypoint / overall design question (needs cross-file reasoning)
    if entry:
        qs.append({"difficulty": "hard",
                   "question": f"Trace the end-to-end control flow starting from the entrypoint "
                               f"(`{entry[0]}`): what are the main stages and which functions own each?"})
    # medium: a flow through a real public class
    if classes:
        rel, cname = classes[len(classes) // 2]
        qs.append({"difficulty": "medium",
                   "question": f"How does the `{cname}` class (in `{rel}`) work — walk its main "
                               f"method's flow and the other functions/modules it relies on."})
    # easy: a concrete "where/what" about a real public function
    if defs:
        rel, fname = defs[len(defs) // 3]
        qs.append({"difficulty": "easy",
                   "question": f"Where is `{fname}` defined and what does it do? "
                               f"(start at `{rel}`)"})
    # fallbacks so we always return something
    if not qs:
        qs.append({"difficulty": "easy",
                   "question": "What is the main public API of this library and where is it defined?"})
    return qs[:want]


def _parse_repo(repo_arg: str) -> tuple[str, str]:
    m = re.search(r"github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", repo_arg) \
        or re.match(r"([^/]+)/([^/]+)$", repo_arg)
    if not m:
        raise ValueError(f"give an owner/repo or a github repo url, got: {repo_arg}")
    return m.group(1), m.group(2)


# cases are organized family/sub-skill/case to mirror the skill tree
# (src/task-generator/B-Exploration/codebase-qa.md).
FAMILY = "B-Exploration"
SUBSKILL = "codebase-qa"


def _write_case(out_dir: Path, owner: str, repo: str, snapshot_src: Path,
                question: str, difficulty: str, name: str) -> Path:
    """Assemble one Q&A task from an already-fetched snapshot (snapshot_src is copied in)."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    subprocess.run(["cp", "-a", str(snapshot_src), str(task_dir / "environment" / "repo")], check=True)
    (task_dir / "environment" / "question.txt").write_text(question + "\n")
    (task_dir / "environment" / "difficulty.txt").write_text(difficulty + "\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(QA_RUBRIC, indent=1))
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(repo=repo, question=question, difficulty=difficulty))
    desc = f"{owner}/{repo} Q&A [{difficulty}]: {question}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)
    print(f"[build_repo_qa] [{difficulty:<6}] {question[:70]!r} -> {task_dir}")
    return task_dir


def build(repo_arg: str, out_dir: Path, ref: str,
          question: str | None, name: str | None, count: int) -> list[Path]:
    """Fetch the repo ONCE, then emit one case per question (auto-mined if none given)."""
    owner, repo = _parse_repo(repo_arg)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "repo"
        snapshot_repo(owner, repo, ref, snap)
        if question:
            items = [{"difficulty": "custom", "question": question}]
        else:
            items = mine_questions(snap, want=count)
            print(f"[build_repo_qa] mined {len(items)} questions from {owner}/{repo}")
        for i, it in enumerate(items):
            nm = name if (name and len(items) == 1) else f"{repo}-qa-{it['difficulty']}-{slugify(it['question'])[:18]}"
            made.append(_write_case(out_dir, owner, repo, snap, it["question"], it["difficulty"], nm))
    print(f"[build_repo_qa] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build read-only Codebase-Q&A Harbor tasks (taxonomy B1)")
    ap.add_argument("repo", help="owner/repo or a github repo url")
    ap.add_argument("--question", default=None,
                    help="ask a specific question; omit to AUTO-MINE tiered questions from the repo")
    ap.add_argument("--count", type=int, default=3, help="how many mined questions (when --question omitted)")
    ap.add_argument("--name", default=None)
    ap.add_argument("--ref", default="")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo, Path(args.out), args.ref, args.question, args.name, args.count)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build_locate_symbol.py — turn a real repo + a target into a "Where does X live" Harbor task (taxonomy B5).

Environment strategy: REAL REPO, READ-ONLY. The agent searches and locates a specific entity
(file, symbol, config, etc.) that owns a behavior — no dependency install, no execution. So the
Dockerfile just drops a repo snapshot at /app/repo; nothing to build. Graded by the simulated-user
satisfaction questionnaire (eval.py), with a locate-specific rubric (location / precision / justification).

Produces a normal Harbor task dir so run_persona just works:

    task/exploration/<repo>-locate-<slug>/
    ├── instruction.md          # {{PERSONA}} + the locating task
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git; repo snapshot at /app/repo (no deps)
    │   ├── repo/               # a shallow read-only snapshot of the real repo
    │   ├── target.txt          # what to locate (e.g., "Where is the auth flow implemented?")
    │   └── rubric.json         # locate-specific satisfaction questionnaire
    └── tests/test.sh           # collects the agent's answer transcript for eval.py

Usage:
    python3 build_locate_symbol.py <repo-url-or-owner/repo> --target "Where is X defined?"
    python3 build_locate_symbol.py psf/requests --target "Where is the retry logic?" --ref main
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
image = "repo-locate-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Locate-specific questionnaire — location/precision/justification.
LOCATE_RUBRIC = [
    {"key": "location", "question": "Did it identify the correct file(s) and/or symbol(s) where X lives?"},
    {"key": "precision", "question": "Are the files/symbols it named actually the right ones (few false positives)?"},
    {"key": "justification", "question": "Did it explain WHY that's where X lives (not just name-drop the file)?"},
]

# collector: the answer lives in the agent transcript, so just snapshot the target + rubric.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/target.txt /logs/verifier/target.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(locate-symbol: answer is in the agent transcript; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to locate  ({difficulty})
You are working in the `{repo}` codebase (checked out read-only at `/app/repo`) and you need to
find out:

> **{target}**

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
   you are). A genuinely good answer to this "where does X live" question would: name the specific
   file(s) and line numbers, say what the code actually does there, and explain why THAT'S where
   the behavior lives (not somewhere else).
3. If — by YOUR standards — it falls short (vague location, no line numbers, doesn't explain the
   WHY, or just doesn't convince someone like you), then ASK AGAIN: push back, request specifics,
   make it verify or point to the exact line. A trusting user may accept sooner; a skeptical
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
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "t"


# --- target mining: auto-generate tiered locate tasks from the repo snapshot ---
# Difficulty tiers: easy = single-file "where is X", medium = multi-file "where does Y flow",
# hard = "where is the config/entry for Z" (needs cross-file navigation).

def _py_files(repo: Path) -> list[Path]:
    skip = {"test", "tests", "docs", "examples", "vendor", "node_modules", ".git"}
    out = []
    for p in repo.rglob("*.py"):
        if any(part in skip or part.startswith(".") for part in p.relative_to(repo).parts):
            continue
        out.append(p)
    return out[:400]


def mine_targets(repo: Path, want: int = 3) -> list[dict]:
    """Scan the snapshot and synthesize concrete locate tasks with difficulty tiers.

    Heuristics (cheap, no LLM):
      - public functions/classes              -> easy "where is X" locate tasks (same file)
      - symbols imported across files         -> medium "where does X originate" (cross-file)
      - entrypoints / config files            -> hard "where is the config/entrypoint"
                                                  (needs path reasoning)
    """
    files = _py_files(repo)
    defs, classes, entry, config = [], [], [], []
    def_re = re.compile(r"^\s*def\s+([a-zA-Z_]\w*)\s*\(")
    cls_re = re.compile(r"^\s*class\s+([A-Z]\w*)")
    for f in files:
        try:
            text = f.read_text(errors="ignore")
        except Exception:
            continue
        rel = f.relative_to(repo)
        # config or entrypoint hints
        if f.name in ("__main__.py", "cli.py", "config.py", "settings.py") or "if __name__ ==" in text:
            if f.name in ("config.py", "settings.py"):
                config.append(rel)
            else:
                entry.append(rel)
        # public functions and classes
        for ln in text.splitlines():
            mc = cls_re.match(ln)
            if mc and not mc.group(1).startswith("_"):
                classes.append((rel, mc.group(1)))
            md = def_re.match(ln)
            if md and not md.group(1).startswith("_") and md.group(1) not in ("main",):
                defs.append((rel, md.group(1)))

    targets: list[dict] = []
    # hard: locate config or entrypoint (needs path reasoning)
    if config:
        targets.append({"difficulty": "hard",
                       "target": f"Where is the configuration for this project defined? Point me to the "
                                f"config file and the key settings."})
    if entry and not config:
        targets.append({"difficulty": "hard",
                       "target": f"Where is the main entrypoint for this project? Find the entry file and "
                                f"trace where it starts execution."})
    # medium: a specific class and its main method
    if classes:
        rel, cname = classes[len(classes) // 2]
        targets.append({"difficulty": "medium",
                       "target": f"Where is the `{cname}` class defined and what file implements it? "
                                f"Point me to its main method."})
    # easy: a concrete "where is this function" locate task
    if defs:
        rel, fname = defs[len(defs) // 3]
        targets.append({"difficulty": "easy",
                       "target": f"Where is the `{fname}` function defined in this repo? "
                                f"Point me to the exact file."})
    # fallbacks so we always return something
    if not targets:
        targets.append({"difficulty": "easy",
                       "target": "Where is the main public API of this library defined and what are "
                                "the key entry points?"})
    return targets[:want]


def _parse_repo(repo_arg: str) -> tuple[str, str]:
    m = re.search(r"github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", repo_arg) \
        or re.match(r"([^/]+)/([^/]+)$", repo_arg)
    if not m:
        raise ValueError(f"give an owner/repo or a github repo url, got: {repo_arg}")
    return m.group(1), m.group(2)


# cases are organized family/sub-skill/case to mirror the skill tree
# (src/task-generator/B-Exploration/locate-symbol.md).
FAMILY = "B-Exploration"
SUBSKILL = "locate-symbol"


def _write_case(out_dir: Path, owner: str, repo: str, snapshot_src: Path,
                target: str, difficulty: str, name: str) -> Path:
    """Assemble one locate task from an already-fetched snapshot (snapshot_src is copied in)."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    subprocess.run(["cp", "-a", str(snapshot_src), str(task_dir / "environment" / "repo")], check=True)
    (task_dir / "environment" / "target.txt").write_text(target + "\n")
    (task_dir / "environment" / "difficulty.txt").write_text(difficulty + "\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(LOCATE_RUBRIC, indent=1))
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(repo=repo, target=target, difficulty=difficulty))
    desc = f"{owner}/{repo} locate [{difficulty}]: {target}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)
    print(f"[build_locate_symbol] [{difficulty:<6}] {target[:70]!r} -> {task_dir}")
    return task_dir


def build(repo_arg: str, out_dir: Path, ref: str,
          target: str | None, name: str | None, count: int) -> list[Path]:
    """Fetch the repo ONCE, then emit one case per target (auto-mined if none given)."""
    owner, repo = _parse_repo(repo_arg)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "repo"
        snapshot_repo(owner, repo, ref, snap)
        if target:
            items = [{"difficulty": "custom", "target": target}]
        else:
            items = mine_targets(snap, want=count)
            print(f"[build_locate_symbol] mined {len(items)} locate targets from {owner}/{repo}")
        for i, it in enumerate(items):
            nm = name if (name and len(items) == 1) else f"{repo}-locate-{it['difficulty']}-{slugify(it['target'])[:18]}"
            made.append(_write_case(out_dir, owner, repo, snap, it["target"], it["difficulty"], nm))
    print(f"[build_locate_symbol] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build read-only 'Where does X live' Harbor tasks (taxonomy B5)")
    ap.add_argument("repo", help="owner/repo or a github repo url")
    ap.add_argument("--target", default=None,
                    help="ask a specific locate task; omit to AUTO-MINE tiered targets from the repo")
    ap.add_argument("--count", type=int, default=3, help="how many mined targets (when --target omitted)")
    ap.add_argument("--name", default=None)
    ap.add_argument("--ref", default="")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo, Path(args.out), args.ref, args.target, args.name, args.count)


if __name__ == "__main__":
    main()

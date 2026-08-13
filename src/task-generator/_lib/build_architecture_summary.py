#!/usr/bin/env python3
"""build_architecture_summary.py — turn a real repo + a module into an Architecture-Summary Harbor task (taxonomy B3).

Environment strategy: REAL REPO, READ-ONLY. The agent reads/searches the code to explain
the layering and dependencies of a module — no dependency install, no execution. So the Dockerfile
just drops a repo snapshot at /app/repo; nothing to build. Graded by the simulated-user satisfaction
questionnaire (eval.py), with an architecture-specific rubric (structure / dependencies / clarity).

Produces a normal Harbor task dir so run_persona just works:

    task/exploration/<repo>-arch-<slug>/
    ├── instruction.md          # {{PERSONA}} + the module to analyze
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + git; repo snapshot at /app/repo (no deps)
    │   ├── repo/               # a shallow read-only snapshot of the real repo
    │   ├── module.txt          # the module/component to explain
    │   └── rubric.json         # architecture-specific satisfaction questionnaire
    └── tests/test.sh           # collects the agent's answer transcript for eval.py

Usage:
    python3 build_architecture_summary.py <repo-url-or-owner/repo> --module "src/auth" --module-desc "authentication layer"
    python3 build_architecture_summary.py psf/requests --module "requests" --ref main --name requests-arch-core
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
image = "repo-arch-env"

[env]
GIT_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

# Architecture-specific questionnaire — structure/dependencies/clarity, NOT Q&A's accuracy/clarity/completeness.
ARCH_RUBRIC = [
    {"key": "structure",     "question": "Did it correctly identify the major layers/components and their purpose?"},
    {"key": "dependencies",  "question": "Did it accurately explain how these components depend on each other?"},
    {"key": "clarity",       "question": "Could you follow the explanation and build a mental model of the architecture?"},
]

# collector: the answer lives in the agent transcript, so just snapshot the module + rubric.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/module.txt /logs/verifier/module.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(architecture-summary: explanation is in the agent transcript; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you want to understand  ({difficulty})
You are working in the `{repo}` codebase (checked out read-only at `/app/repo`) and you want
to understand the architecture of:

> **{module_desc}** (located at `{module_path}`)

Your goal is to understand and explain the internal structure, layering, and dependencies of
this module — how it's organized, what components it has, and how they interact.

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
   you are). A genuinely good explanation would: name the main components/modules, explain their
   purpose, describe how they relate to each other, and identify the layer/abstraction boundaries.
3. If — by YOUR standards — it falls short (vague structure, misses key components, doesn't explain
   dependencies clearly, or just doesn't give you a solid mental model), then ASK AGAIN: push back,
   request specifics, ask about how components interact, make it clarify the relationships. A trusting
   user may accept sooner; a skeptical user keeps probing until they truly understand. Let your persona
   drive how hard you push.

Keep going turn by turn until YOU have a clear mental model of the architecture — not a fixed
number of rounds, however many it takes for someone like you. Only when you genuinely understand,
restate the final architecture once in your own words as your closing.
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
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "arch"


def _py_files(repo: Path) -> list[Path]:
    """Find Python files, skipping test/doc/vendor dirs."""
    skip = {"test", "tests", "docs", "examples", "vendor", "node_modules", ".git"}
    out = []
    for p in repo.rglob("*.py"):
        if any(part in skip or part.startswith(".") for part in p.relative_to(repo).parts):
            continue
        out.append(p)
    return out[:400]


def mine_modules(repo: Path, want: int = 2) -> list[dict]:
    """Scan the snapshot and identify meaningful modules with difficulty tiers.

    Heuristics (cheap, no LLM):
      - a package/__init__.py with imports -> easy "what's in this package"
      - a directory with multiple .py files & clear purpose -> medium "internal structure"
      - a complex module tree with cross-references -> hard "layering and architecture"
    """
    files = _py_files(repo)
    if not files:
        # Fallback: return a generic module target
        return [{"difficulty": "medium", "module": "src/", "module_desc": "the main source module"}]

    # Find packages (dir with __init__.py)
    packages = set()
    for f in files:
        if f.name == "__init__.py":
            packages.add(f.parent.relative_to(repo))

    modules: list[dict] = []

    # easy: a top-level package
    if packages:
        pkg_list = sorted(packages, key=lambda p: len(p.parts))
        if pkg_list:
            easy_pkg = pkg_list[0]
            modules.append({
                "difficulty": "easy",
                "module": str(easy_pkg),
                "module_desc": f"the `{easy_pkg.name}` module"
            })

    # medium: a middle-level package or subsystem
    if len(pkg_list) > 1:
        med_pkg = pkg_list[len(pkg_list) // 2]
        modules.append({
            "difficulty": "medium",
            "module": str(med_pkg),
            "module_desc": f"the `{med_pkg.name}` subsystem"
        })

    # hard: analyze the overall structure of the whole repo
    if len(files) > 10:
        # Pick the main top-level or the deepest package as the "architecture" target
        top_level = next((p for p in pkg_list if len(p.parts) <= 2), None)
        if top_level:
            modules.append({
                "difficulty": "hard",
                "module": str(top_level),
                "module_desc": f"the overall architecture and layering of `{top_level.name}`"
            })

    # Fallback: always return something
    if not modules:
        modules.append({
            "difficulty": "medium",
            "module": "src/",
            "module_desc": "the structure and dependencies of the main source"
        })

    return modules[:want]


def _parse_repo(repo_arg: str) -> tuple[str, str]:
    m = re.search(r"github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", repo_arg) \
        or re.match(r"([^/]+)/([^/]+)$", repo_arg)
    if not m:
        raise ValueError(f"give an owner/repo or a github repo url, got: {repo_arg}")
    return m.group(1), m.group(2)


# cases are organized family/sub-skill/case to mirror the skill tree
# (src/task-generator/B-Exploration/architecture-summary.md).
FAMILY = "B-Exploration"
SUBSKILL = "architecture-summary"


def _write_case(out_dir: Path, owner: str, repo: str, snapshot_src: Path,
                module: str, module_desc: str, difficulty: str, name: str) -> Path:
    """Assemble one Architecture-Summary task from an already-fetched snapshot."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    subprocess.run(["cp", "-a", str(snapshot_src), str(task_dir / "environment" / "repo")], check=True)
    (task_dir / "environment" / "module.txt").write_text(f"{module}\n")
    (task_dir / "environment" / "module_desc.txt").write_text(module_desc + "\n")
    (task_dir / "environment" / "difficulty.txt").write_text(difficulty + "\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(ARCH_RUBRIC, indent=1))
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(repo=repo, module_desc=module_desc, module_path=module, difficulty=difficulty))
    desc = f"{owner}/{repo} Architecture [{difficulty}]: explain {module_desc}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)
    print(f"[build_architecture_summary] [{difficulty:<6}] {module_desc[:70]!r} -> {task_dir}")
    return task_dir


def build(repo_arg: str, out_dir: Path, ref: str,
          module: str | None, module_desc: str | None, name: str | None, count: int) -> list[Path]:
    """Fetch the repo ONCE, then emit one case per module (auto-mined if none given)."""
    owner, repo = _parse_repo(repo_arg)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "repo"
        snapshot_repo(owner, repo, ref, snap)
        if module:
            items = [{"difficulty": "custom", "module": module, "module_desc": module_desc or module}]
        else:
            items = mine_modules(snap, want=count)
            print(f"[build_architecture_summary] mined {len(items)} modules from {owner}/{repo}")
        for i, it in enumerate(items):
            nm = name if (name and len(items) == 1) else f"{repo}-arch-{it['difficulty']}-{slugify(it['module_desc'])[:18]}"
            made.append(_write_case(out_dir, owner, repo, snap, it["module"], it["module_desc"],
                                    it["difficulty"], nm))
    print(f"[build_architecture_summary] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build read-only Architecture-Summary Harbor tasks (taxonomy B3)")
    ap.add_argument("repo", help="owner/repo or a github repo url")
    ap.add_argument("--module", default=None,
                    help="specify a module to analyze; omit to AUTO-MINE modules from the repo")
    ap.add_argument("--module-desc", default=None,
                    help="human-friendly description of the module (used in instruction)")
    ap.add_argument("--count", type=int, default=2, help="how many mined modules (when --module omitted)")
    ap.add_argument("--name", default=None)
    ap.add_argument("--ref", default="")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.repo, Path(args.out), args.ref, args.module, args.module_desc, args.name, args.count)


if __name__ == "__main__":
    main()

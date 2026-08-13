#!/usr/bin/env python3
"""build_prototype_spike.py — turn a prototype idea spec into a Prototype Spike Harbor task (taxonomy H3).

Environment strategy: GREENFIELD SCAFFOLD. The agent is given a feature idea or architectural
concept to explore, and must rough out a prototype to prove it's feasible (or find blockers).
No production code — the prototype is throwaway, used to answer "can we do this?" or "what would
this look like?".

Graded by simulated-user satisfaction questionnaire (eval.py), with a prototype-spike-specific
rubric (feasibility / implementation / iteration).

Produces a normal Harbor task dir so run_persona just works:

    task/H-Sandbox/<prototype-name>/
    ├── instruction.md          # {{PERSONA}} + the feature idea + success criteria
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # runtime for the prototype (Python, Node, Go, etc.)
    │   ├── rubric.json         # prototype-spike satisfaction questionnaire
    │   └── seed/               # optional: starter files/scaffolds
    └── tests/test.sh           # collects the prototype code for eval.py

Usage:
    python3 build_prototype_spike.py \
        --idea "Can we use WASM for the web worker pool?" \
        --context "Our workers are bottlenecked on CPU; we're exploring whether WASM can help." \
        --language python \
        --name spike-wasm-workers \
        --success "Create a simple WASM module, load it in Python, call it, and measure latency vs Python."

    python3 build_prototype_spike.py \
        --idea "API versioning via Accept header + content-type negotiation" \
        --context "Currently we version via URL path; exploring if header-based is cleaner." \
        --language javascript \
        --name spike-api-versioning \
        --success "Build a simple Express server with header-based versioning; show v1 and v2 endpoints work."
"""
import argparse
import json
import re
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

# Prototype spike environments: pick by language
DOCKERFILES = {
    "python": """FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    ca-certificates \\
    build-essential \\
    curl \\
    && rm -rf /var/lib/apt/lists/*

# Install common Python tools and libraries for prototyping
RUN pip install --no-cache-dir \\
    Flask \\
    FastAPI \\
    uvicorn \\
    requests \\
    numpy \\
    pydantic \\
    pytest

WORKDIR /app
ENV PATH="/root/.local/bin:$PATH"
ENV PYTHONUNBUFFERED=1
""",
    "javascript": """FROM node:20-slim

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    ca-certificates \\
    curl \\
    build-essential \\
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g \\
    express \\
    typescript \\
    ts-node \\
    jest \\
    axios

WORKDIR /app
ENV NODE_ENV=development
""",
    "go": """FROM golang:1.22-alpine

RUN apk add --no-cache \\
    git \\
    ca-certificates \\
    curl \\
    build-base

WORKDIR /app
ENV CGO_ENABLED=1
""",
    "rust": """FROM rust:latest

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    ca-certificates \\
    curl \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
""",
}

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "prototype-spike-env"

[verification]
command = "/tests/test.sh"
"""

# Prototype spike-specific questionnaire — focused on feasibility proof and iteration
PROTOTYPE_SPIKE_RUBRIC = [
    {"key": "feasibility", "question": "Did the prototype clearly prove (or disprove) the feasibility of the idea?"},
    {"key": "implementation", "question": "Did the prototype actually run and demonstrate the core concept?"},
    {"key": "iteration", "question": "If the agent hit issues, did they refine/iterate on the prototype to address them?"},
]

# collector: snapshots the prototype code for eval.py
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier

# Snapshot any source files the agent wrote (Python, JS, Go, Rust, etc.)
for ext in py js ts go rs java cpp cc c h hpp; do
  find /app -maxdepth 1 -name "*.${ext}" -exec cp {} /logs/verifier/ \\; 2>/dev/null || true
  find /app -maxdepth 2 -type d -name "src" -exec find {} -maxdepth 1 -name "*.${ext}" -exec cp {} /logs/verifier/ \\; 2>/dev/null || true
done

# Snapshot Dockerfile, package.json, Cargo.toml, go.mod if present
for f in Dockerfile package.json Cargo.toml go.mod pyproject.toml setup.py; do
  [ -f /app/$f ] && cp /app/$f /logs/verifier/ 2>/dev/null || true
done

# Snapshot any output or test results
if [ -d /app/output ]; then
  cp -r /app/output /logs/verifier/ 2>/dev/null || true
fi

# Snapshot logs or debug files
find /app -maxdepth 1 -name "*.log" -exec cp {} /logs/verifier/ \\; 2>/dev/null || true

echo "(prototype-spike: code and artifacts are in the files written; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to do

You have an idea for a feature or architectural approach. Your job is to:
1. **Understand the problem** and constraints
2. **Rough out a working prototype** to test the idea
3. **Run the prototype** to prove the concept works (or find blockers)
4. **Report what you learned** — is this feasible? What would be needed to productionize?

This is throwaway code — you're NOT writing production-quality code or tests. You're just proving
the idea is sound (or finding out it's not). Once you're done, this code is thrown away.

## The idea

**Concept:** {idea}

**Context:** {context}

**Success criteria:** {success}

Read the above carefully. Your goal is to **prove or disprove feasibility** — not to ship the
feature or build it perfectly.

## How you work

1. **Understand what "works"**: Re-read the success criteria above. That's what you're trying to
   demonstrate. Make sure you understand what "done" means.

2. **Sketch the architecture**: Don't write code yet. In a README or comment, sketch out:
   - What's the core idea?
   - What are the main components/layers?
   - What could go wrong?
   - Is there a smaller prototype to try first?

3. **Start small**: Don't try to build the whole thing. Start with a minimal example that
   exercises the core idea. For example:
   - Instead of "full API versioning", build one endpoint with v1 and v2
   - Instead of "async job queue", write a simple in-memory queue with one worker
   - Instead of "WASM module", write a tiny function and call it

4. **Write the prototype**:
   ```bash
   cd /app
   # Use Copilot CLI to help write the prototype
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   copilot -p "write a minimal prototype that [your idea]. Make it runnable in 5 minutes." \\
     --yolo --model claude-haiku-4-5 --output-format json
   ```

5. **Run it**:
   - If Python: `python3 /app/main.py`
   - If JavaScript: `node /app/index.js`
   - If Go: `go run /app/main.go`
   - If Rust: `cargo run`
   - Show that it works — output should be clear

6. **Refine if needed**: If the first try doesn't work, iterate quickly:
   - What's the error?
   - Can you simplify further?
   - Do you need a different approach?
   - Run it again to verify the fix

7. **Report back**:
   - Did the prototype work? Show the output.
   - Did it prove the idea is feasible?
   - What would be needed to make this production-ready?
   - Any surprises or blockers?

## Artifacts

- Your prototype code: `/app/` (Python, JavaScript, Go, Rust — whatever you wrote)
- Output or logs: `/app/output/` or any `.log` files
- Architecture sketch: a README or comments in the code

## Rules

- This is throwaway code. Don't worry about style, tests, or edge cases — just make it work.
- If something doesn't work, iterate quickly (don't spend >30 min on one bug).
- Use the Copilot CLI to help, but YOU drive the prototyping.
- At the end, be honest: does the idea seem feasible or not?
"""

README_TEMPLATE = """# Prototype Spike: {idea}

## Context

{context}

## Success Criteria

{success}

## What to do

See `instruction.md` for the full task. In brief:
1. Sketch the architecture
2. Write a minimal prototype
3. Run it
4. Report what you learned

## Prototype Files

- Main code: `/app/` (varies by language)
- Output: `/app/output/` or logs

## How to run

See the instructions in `instruction.md` for language-specific commands.
"""


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "prototype"


FAMILY = "H-Sandbox"
SUBSKILL = "prototype-spike"


def _write_case(
    out_dir: Path,
    idea: str,
    context: str,
    language: str,
    success: str,
    name: str,
) -> Path:
    """Assemble one prototype-spike task."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment" / "seed").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Write rubric
    (task_dir / "environment" / "rubric.json").write_text(
        json.dumps(PROTOTYPE_SPIKE_RUBRIC, indent=1)
    )

    # Dockerfile
    dockerfile_content = DOCKERFILES.get(language.lower(), DOCKERFILES["python"])
    (task_dir / "environment" / "Dockerfile").write_text(dockerfile_content)

    # instruction.md
    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(
            idea=idea,
            context=context,
            success=success,
        )
    )

    # task.toml
    desc = f"Prototype spike: {idea[:60]}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    # tests/test.sh collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    # README
    (task_dir / "README.md").write_text(
        README_TEMPLATE.format(
            idea=idea,
            context=context,
            success=success,
        )
    )

    print(f"[build_prototype_spike] {idea[:50]}... -> {task_dir}")
    return task_dir


def build(
    out_dir: Path,
    idea: str,
    context: str,
    language: str,
    success: str,
    name: str | None,
) -> list[Path]:
    """Create one prototype-spike task from a spec."""
    made = []
    nm = name or f"spike-{slugify(idea)[:20]}"
    made.append(
        _write_case(out_dir, idea, context, language, success, nm)
    )
    print(f"[build_prototype_spike] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(
        description="build Prototype Spike Harbor tasks (taxonomy H3)"
    )
    ap.add_argument(
        "--idea",
        required=True,
        help="the feature idea or architectural concept to prototype",
    )
    ap.add_argument(
        "--context",
        required=True,
        help="context/motivation: why are we exploring this?",
    )
    ap.add_argument(
        "--language",
        required=True,
        choices=["python", "javascript", "go", "rust"],
        help="language for the prototype",
    )
    ap.add_argument(
        "--success",
        required=True,
        help="success criteria: what does a working prototype look like?",
    )
    ap.add_argument(
        "--name",
        default=None,
        help="task name (defaults to spike-<slugified-idea>)",
    )
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    build(
        Path(args.out),
        args.idea,
        args.context,
        args.language,
        args.success,
        args.name,
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build_external_lookup.py — turn a lookup query into an External Lookup Harbor task (taxonomy B4).

Environment strategy: INTERNET-ENABLED SANDBOX. The agent needs web access to search for docs,
issues, best practices, and error messages. The Dockerfile sets up a minimal environment with
internet access (via Docker bridge network), curl, and basic tools for searching.

Graded by simulated-user satisfaction questionnaire (eval.py), with an external-lookup-specific
rubric (accuracy_sources / relevance / completeness_on_sources).

Produces a normal Harbor task dir so run_persona just works:

    task/exploration/<lookup-slug>/
    ├── instruction.md          # {{PERSONA}} + the lookup request
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim with curl, jq, ripgrep + internet access
    │   ├── lookup_request.txt  # what the user is asking to look up
    │   └── rubric.json         # external-lookup satisfaction questionnaire
    └── tests/test.sh           # collects the agent's findings for eval.py

Usage:
    python3 build_external_lookup.py --query "how should I use pytest fixtures?" --context "Python testing"
    python3 build_external_lookup.py --query "RequestError timeout" --context "aiohttp library" --name lookup-aiohttp-timeout
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

# Internet-enabled environment: allows network access for searching docs/issues.
# Uses bridge network (default), so the agent can reach the internet.
DOCKERFILE = """FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \\
    curl \\
    jq \\
    ripgrep \\
    git \\
    ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PATH="/root/.local/bin:$PATH"

# Install copilot CLI for use in the task
RUN curl -fsSL https://gh.io/copilot-install | bash || true
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "external-lookup-env"

[verification]
command = "/tests/test.sh"
"""

# External lookup-specific questionnaire — focused on source quality and accuracy.
LOOKUP_RUBRIC = [
    {"key": "accuracy_sources", "question": "Did it find accurate, authoritative sources (official docs, real issues, reliable tutorials)?"},
    {"key": "relevance", "question": "Were the sources it found actually relevant to what you asked for (not tangential)?"},
    {"key": "source_synthesis", "question": "Did it synthesize across sources well, or just dump links? (pieced together a coherent picture)"},
]

# collector: the findings live in the agent transcript, so just snapshot the request + rubric.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/lookup_request.txt /logs/verifier/lookup_request.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "(external-lookup: findings are in the agent transcript; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to look up
You have a specific question that requires searching the internet for documentation, GitHub issues,
StackOverflow answers, or best-practice guides:

> **{query}**

Context: {context}

# How you work — this is a CONVERSATION, not a one-shot task
You do NOT search the web yourself. You ask an assistant (the **Copilot CLI**) to search and
synthesize what it finds. Each turn:

1. Ask in your OWN voice (let your persona above shape how you phrase it):
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   copilot -p "<what you want to look up, in your own words>" --yolo --model claude-haiku-4.5 --output-format json
   ```

2. READ its findings and judge them **by your own standards**:
   - Are the sources it cites real and authoritative (official docs, actual GitHub issues, reputable tutorials)?
   - Are they actually relevant to what you asked, or off-topic?
   - Did it synthesize them into a coherent answer, or just dump links?

3. If — by YOUR standards — it falls short (cites low-quality sources, misses the point, or doesn't
   explain how the sources answer your question), then ASK AGAIN: push back, ask for better sources,
   request it verify its claims, or ask it to explain the connection.

A trusting user may accept sooner; a skeptical user keeps probing for authoritative sources. Let
your persona drive how hard you push.

Keep going turn by turn until YOU are satisfied — however many turns it takes for someone like you.
When you're genuinely satisfied, restate the final answer and cite the key sources it found.
"""


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "q"


FAMILY = "B-Exploration"
SUBSKILL = "external-lookup"


def _write_case(out_dir: Path, query: str, context: str, name: str) -> Path:
    """Assemble one external-lookup task."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    (task_dir / "environment" / "lookup_request.txt").write_text(f"{query}\nContext: {context}\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(LOOKUP_RUBRIC, indent=1))
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(query=query, context=context))
    desc = f"External lookup: {query} ({context})"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)
    print(f"[build_external_lookup] {query[:60]!r} ({context}) -> {task_dir}")
    return task_dir


def build(out_dir: Path, query: str, context: str, name: str | None) -> list[Path]:
    """Create one external-lookup task from a query."""
    made = []
    nm = name or f"lookup-{slugify(query)[:25]}"
    made.append(_write_case(out_dir, query, context, nm))
    print(f"[build_external_lookup] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build internet-lookup Harbor tasks (taxonomy B4)")
    ap.add_argument("--query", required=True, help="what you want to look up")
    ap.add_argument("--context", default="general", help="context/area of knowledge (e.g., 'Python testing', 'aiohttp library')")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(Path(args.out), args.query, args.context, args.name)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
r"""build_quick_check.py — turn a verification problem into a Quick Check Harbor task (taxonomy H4).

Environment strategy: SANDBOX WITH PYTHON RUNTIME. The agent receives a small code snippet or
algorithm to verify and tests it interactively. No repo deps — just Python with test libraries.
The agent writes throwaway verification code, runs it, and reports whether the snippet works,
edge cases found, and any issues discovered.

Graded by simulated-user satisfaction questionnaire (eval.py), with a quick-check-specific
rubric (correctness / completeness / clarity).

Produces a normal Harbor task dir so run_persona just works:

    task/H-Sandbox/quick-check/
    ├── instruction.md          # {{PERSONA}} + the code snippet to verify
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim with pytest, numpy, etc
    │   ├── problem.txt         # the code snippet or verification problem
    │   ├── rubric.json         # quick-check satisfaction questionnaire
    │   └── hint.txt            # optional hint (edge cases to check, etc)
    └── tests/test.sh           # collects the agent's findings for eval.py

Usage:
    python3 build_quick_check.py \
        --problem "Does this regex match email addresses correctly?" \
        --snippet 'import re; pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"' \
        --edge-cases "empty string, no @, multiple @, special chars"

    python3 build_quick_check.py \
        --problem "Is this sorting algorithm correct?" \
        --snippet "def bubble_sort(arr): ..." \
        --edge-cases "empty list, single element, duplicates, negative numbers"

    python3 build_quick_check.py \
        --problem "Does this date parsing function handle leap years?" \
        --snippet "from datetime import datetime; def parse_date(s): ..." \
        --edge-cases "Feb 29 leap year, Feb 29 non-leap, invalid dates"
"""
import argparse
import json
import re
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

DOCKERFILE_TEMPLATE = """FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

# Install test + utility libraries for quick verification
RUN pip install --no-cache-dir \\
    pytest \\
    pytest-cov \\
    numpy \\
    pandas \\
    requests \\
    pydantic

WORKDIR /app
ENV PATH="/root/.local/bin:$PATH"
ENV PYTHONUNBUFFERED=1
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "quick-check-env"

[verification]
command = "/tests/test.sh"
"""

# Quick-check-specific questionnaire — focused on verification quality.
QUICK_CHECK_RUBRIC = [
    {"key": "correctness", "question": "Did the assistant correctly verify whether the code snippet works?"},
    {"key": "completeness", "question": "Did the agent check edge cases and boundary conditions thoroughly?"},
    {"key": "clarity", "question": "Were the findings and test results clearly explained?"},
]

# Collector: the verification results live in the agent's test output, so snapshot the problem + findings.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier

# Copy the problem statement
cp /app/problem.txt /logs/verifier/problem.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true

# Copy any verification scripts the agent wrote
find /app -maxdepth 1 -name "*.py" -type f -exec cp {} /logs/verifier/ \\; 2>/dev/null || true

# Copy any test output / logs
if [ -d /app/logs ]; then
  cp -r /app/logs/* /logs/verifier/ 2>/dev/null || true
fi

# Try to capture pytest output if tests were run
if [ -f /app/test_results.txt ]; then
  cp /app/test_results.txt /logs/verifier/ 2>/dev/null || true
fi

echo "(quick-check: verification results are in the agent's test output and scripts; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to verify

You have a small code snippet or algorithm and a verification problem. Your job is to
TEST it interactively and report what you find.

**Problem:** {problem}

**Code snippet:**
```
{snippet}
```

**Edge cases to check (if any):** {edge_cases}

# How you work — this is INTERACTIVE VERIFICATION

You do NOT just read the code. You WRITE TEST CODE to verify whether it works correctly.
Each turn:

1. **Set up a Python script or REPL**: Create a file `/app/verify_check.py` or use ipython
   ```bash
   cd /app
   python3 verify_check.py
   # or
   ipython
   ```

2. **Import and test**: Write code that exercises the snippet
   ```python
   # Paste the snippet from above
   {snippet}

   # Now write tests that verify it works
   test_cases = [
      # basic case
      # edge cases
      # boundary cases
   ]

   for test in test_cases:
       result = your_function(test)
       print(f"Test {{test}}: {{result}}")
   ```

3. **Identify issues**: As you test, note:
   - Does it work for the basic case?
   - Does it handle the edge cases correctly?
   - Any unexpected behavior or crashes?
   - Any gotchas or gotchas?

4. **Report findings**: Write a summary script `/app/findings.py` or notebook that shows:
   - What works and what doesn't
   - Which edge cases fail (if any)
   - Whether the code snippet is correct or has bugs
   - Recommended fixes if bugs found

Use the Copilot CLI to help you write verification code:

```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
copilot -p "Write test cases to verify whether this code snippet works correctly" --yolo --model claude-haiku-4.5 --output-format json
```

Your goal is to come away with a definitive answer: "This code works correctly" or
"This code has a bug in case X" or "This code doesn't handle edge case Y".
When you're satisfied with your testing, write a clear summary of your findings.
"""


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "check"


FAMILY = "H-Sandbox"
SUBSKILL = "quick-check"


def _write_case(out_dir: Path, problem: str, snippet: str, edge_cases: str, name: str) -> Path:
    """Assemble one quick-check task."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Write problem and edge cases
    (task_dir / "environment" / "problem.txt").write_text(f"Problem: {problem}\n\nEdge cases to check: {edge_cases}\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(QUICK_CHECK_RUBRIC, indent=1))

    # Build Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE_TEMPLATE)

    # instruction.md — format snippet for safe display (truncate if too long)
    snippet_display = snippet[:500] if len(snippet) <= 500 else snippet[:500] + "\n... (truncated)"
    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(problem=problem, snippet=snippet_display, edge_cases=edge_cases)
    )

    desc = f"Quick check: {problem}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_quick_check] {problem} -> {task_dir}")
    return task_dir


def build(
    out_dir: Path,
    problem: str,
    snippet: str,
    edge_cases: str,
    name: str | None,
) -> list[Path]:
    """Create one quick-check task from a verification problem."""
    made = []
    nm = name or f"check-{slugify(problem)[:20]}"
    made.append(_write_case(out_dir, problem, snippet, edge_cases, nm))
    print(f"[build_quick_check] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build Quick Check Harbor tasks (taxonomy H4)")
    ap.add_argument("--problem", required=True, help="the verification problem (what to check?)")
    ap.add_argument("--snippet", required=True, help="the code snippet to verify")
    ap.add_argument("--edge-cases", required=True, help="edge cases / boundary conditions to check")
    ap.add_argument("--name", default=None, help="task name (auto-generated if not provided)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(Path(args.out), args.problem, args.snippet, args.edge_cases, args.name)


if __name__ == "__main__":
    main()

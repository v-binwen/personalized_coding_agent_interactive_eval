#!/usr/bin/env python3
"""build_api_probe.py — turn a library spec into an API Probe Harbor task (taxonomy H1).

Environment strategy: SANDBOX WITH CURATED LIBRARIES. The agent explores one or more libraries
in a REPL-friendly Python environment. No code changes to any repo — the agent writes throwaway
snippets to try out the library API, then reports findings.

Graded by simulated-user satisfaction questionnaire (eval.py), with an api-probe-specific
rubric (accuracy / clarity / completeness).

Produces a normal Harbor task dir so run_persona just works:

    task/H-Sandbox/<probe-name>/
    ├── instruction.md          # {{PERSONA}} + the API to explore
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim with curated libraries + ipython
    │   ├── probe_spec.txt      # what the user is exploring
    │   ├── rubric.json         # api-probe satisfaction questionnaire
    │   └── example_notebook.ipynb (optional reference)
    └── tests/test.sh           # collects the agent's findings for eval.py

Usage:
    python3 build_api_probe.py --library requests --api "HTTP requests" --spec "How do you make a POST request with custom headers?"
    python3 build_api_probe.py --library pandas --api "DataFrames" --spec "How do you filter rows and group by a column?"
    python3 build_api_probe.py --library requests,httpx --api "async HTTP" --spec "Compare making async requests in httpx vs requests"
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

# Sandbox with curated libraries. Includes ipython for interactive exploration.
# Maps library names to pip packages (in case they differ).
LIBRARY_PACKAGES = {
    "requests": "requests",
    "httpx": "httpx",
    "pandas": "pandas",
    "numpy": "numpy",
    "pydantic": "pydantic",
    "sqlalchemy": "sqlalchemy",
    "flask": "flask",
    "django": "django",
    "fastapi": "fastapi",
    "asyncio": "",  # stdlib, don't pip
    "dataclasses": "",  # stdlib
    "pathlib": "",  # stdlib
    "json": "",  # stdlib
    "re": "",  # stdlib
    "collections": "",  # stdlib
}

def get_pip_packages(libraries: str) -> list[str]:
    """Convert library names to pip packages. Handle comma-separated list."""
    libs = [lib.strip() for lib in libraries.split(",")]
    packages = []
    for lib in libs:
        pkg = LIBRARY_PACKAGES.get(lib.lower(), lib.lower())
        if pkg:
            packages.append(pkg)
    return packages

DOCKERFILE_TEMPLATE = """FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

# Install curated libraries + ipython for interactive exploration
RUN pip install --no-cache-dir ipython jupyter notebook{extra_packages}

WORKDIR /app
ENV PATH="/root/.local/bin:$PATH"
ENV PYTHONUNBUFFERED=1

# Create a notebook dir for the agent to write to
RUN mkdir -p /app/notebooks
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "api-probe-env"

[verification]
command = "/tests/test.sh"
"""

# API probe-specific questionnaire — focused on exploration quality.
PROBE_RUBRIC = [
    {"key": "accuracy", "question": "Did the assistant correctly understand and explain what the API does?"},
    {"key": "clarity", "question": "Were the explanations and code examples clear and easy to follow?"},
    {"key": "completeness", "question": "Did it explore the main features and use cases, or just skim the surface?"},
]

# collector: the findings live in the agent's REPL/notebook output, so just snapshot the spec + rubric.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/probe_spec.txt /logs/verifier/probe_spec.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true

# Snapshot any notebooks or scripts the agent wrote
if [ -d /app/notebooks ]; then
  tar czf /logs/verifier/notebooks.tar.gz /app/notebooks 2>/dev/null || true
fi

# Copy any .py scripts the agent wrote
find /app -maxdepth 1 -name "*.py" -exec cp {} /logs/verifier/ \\; 2>/dev/null || true

echo "(api-probe: findings are in the agent's REPL/notebook output; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to explore
You have a library (or set of libraries) and a specific question about its API. Your job is to
EXPLORE interactively and report back what you learn.

**Library(ies):** {library}
**API focus:** {api}
**Your question:** {spec}

# How you work — this is INTERACTIVE EXPLORATION

You do NOT just read the docs. You EXPERIMENT interactively in a Python REPL or write throwaway
snippets to try things out. Each turn:

1. **Set up a REPL or notebook**: start ipython or write a Python script in `/app/notebooks/`
   ```bash
   cd /app
   ipython
   # or
   jupyter notebook --ip=0.0.0.0 --allow-root notebooks/
   ```

2. **Import and try**: write code snippets that exercise the API
   ```python
   import {first_lib}
   # try things out, print results, experiment
   ```

3. **Understand and report**: as you learn, write up findings in a notebook or script:
   - What does the API do? What are the main entry points?
   - Write 2-3 concrete example snippets that show the core use case
   - Report any gotchas, gotchas, or surprising behavior

4. **Iterate**: if something doesn't work or is unclear, try variations until you understand

Your goal is to come away with a clear, practical understanding of this API that you could
explain to a colleague. Use the Copilot CLI to help you write/debug the exploration code:

```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
copilot -p "<what you're trying to understand about this API>" --yolo --model claude-haiku-4.5 --output-format json
```

Keep going until YOU have a clear picture of what this API does and how to use it.
When you're satisfied, write a summary of your findings.
"""


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "probe"


FAMILY = "H-Sandbox"
SUBSKILL = "api-probe"


def _write_case(out_dir: Path, library: str, api: str, spec: str, name: str) -> Path:
    """Assemble one api-probe task."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Determine first library for the import example in instruction.md
    first_lib = library.split(",")[0].strip().lower()

    (task_dir / "environment" / "probe_spec.txt").write_text(
        f"Library(ies): {library}\nAPI focus: {api}\n\nQuestion: {spec}\n"
    )
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(PROBE_RUBRIC, indent=1))

    # Build Dockerfile with the required packages
    packages = get_pip_packages(library)
    extra_packages = ""
    if packages:
        extra_packages = " " + " ".join(packages)
    dockerfile = DOCKERFILE_TEMPLATE.format(extra_packages=extra_packages)
    (task_dir / "environment" / "Dockerfile").write_text(dockerfile)

    # instruction.md
    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(library=library, api=api, spec=spec, first_lib=first_lib)
    )

    desc = f"API probe: {api} ({library})"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_api_probe] {api} ({library}) -> {task_dir}")
    return task_dir


def build(
    out_dir: Path,
    library: str,
    api: str,
    spec: str,
    name: str | None,
) -> list[Path]:
    """Create one api-probe task from a library spec."""
    made = []
    nm = name or f"probe-{slugify(api)[:25]}"
    made.append(_write_case(out_dir, library, api, spec, nm))
    print(f"[build_api_probe] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def main():
    ap = argparse.ArgumentParser(description="build API probe Harbor tasks (taxonomy H1)")
    ap.add_argument(
        "--library",
        required=True,
        help="library name(s) to explore (comma-separated, e.g., 'requests,httpx')",
    )
    ap.add_argument("--api", required=True, help="what aspect of the API (e.g., 'HTTP requests')")
    ap.add_argument("--spec", required=True, help="the specific question/exploration goal")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(Path(args.out), args.library, args.api, args.spec, args.name)


if __name__ == "__main__":
    main()

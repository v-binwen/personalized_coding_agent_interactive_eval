#!/usr/bin/env python3
"""build_data_script.py — turn a data script spec into a One-off Data Script Harbor task (taxonomy H2).

Environment strategy: GREENFIELD WITH DATA FILES. The agent is given a dataset (CSV, JSON, etc.)
and a concrete transformation goal, and must write a throwaway script to accomplish it. No
persistent changes to any repo — the agent writes a one-off script, runs it to verify, and
reports the result.

Graded by simulated-user satisfaction questionnaire (eval.py), with a data-script-specific
rubric (usability / fit / quality).

Produces a normal Harbor task dir so run_persona just works:

    task/H-Sandbox/<script-name>/
    ├── instruction.md          # {{PERSONA}} + the data + transformation goal
    ├── task.toml               # verification = /tests/test.sh (a collector, not a test)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim with data tools (pandas, jq, etc.)
    │   ├── data/               # the input data files (CSV, JSON, etc.)
    │   ├── rubric.json         # data-script satisfaction questionnaire
    │   └── README.md           # brief description of the data
    └── tests/test.sh           # collects the script output for eval.py

Usage:
    python3 build_data_script.py \
        --data-file input.csv \
        --data-format csv \
        --goal "pivot the data: group by region, sum sales by month" \
        --sample "First 3 rows of input.csv show: region,month,sales" \
        --name data-csv-pivot

    python3 build_data_script.py \
        --data-file events.json \
        --data-format json \
        --goal "extract timestamps and convert to ISO 8601, output as newline JSON" \
        --sample "events.json contains: [{timestamp: 1234567890, event: 'login'}, ...]" \
        --name data-json-timestamps
"""
import argparse
import json
import re
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

# Data script environment: Python with common data tools
DOCKERFILE_TEMPLATE = """FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    ca-certificates \\
    jq \\
    && rm -rf /var/lib/apt/lists/*

# Install data processing libraries
RUN pip install --no-cache-dir \\
    pandas \\
    openpyxl \\
    sqlalchemy \\
    polars \\
    pyarrow

WORKDIR /app
ENV PATH="/root/.local/bin:$PATH"
ENV PYTHONUNBUFFERED=1
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "data-script-env"

[verification]
command = "/tests/test.sh"
"""

# Data script-specific questionnaire — focused on correctness and usability of the one-off script
DATA_SCRIPT_RUBRIC = [
    {"key": "usability", "question": "Did the script actually run and produce output without errors?"},
    {"key": "fit", "question": "Does the output match what you asked for (right format, right transformations)?"},
    {"key": "quality", "question": "Is the script understandable and reasonably well-structured (not just a hack)?"},
]

# collector: snapshots the output and script for eval.py
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier

# Snapshot any Python scripts the agent wrote
find /app -maxdepth 1 -name "*.py" -exec cp {} /logs/verifier/ \\; 2>/dev/null || true

# Snapshot any shell scripts the agent wrote
find /app -maxdepth 1 -name "*.sh" -exec cp {} /logs/verifier/ \\; 2>/dev/null || true

# Snapshot output (if the script was run and produced output)
if [ -d /app/output ]; then
  cp -r /app/output /logs/verifier/ 2>/dev/null || true
fi

# Snapshot any generated data files (CSV, JSON, etc.)
for ext in csv json txt tsv xlsx; do
  find /app -maxdepth 1 -name "*.${ext}" -exec cp {} /logs/verifier/ \\; 2>/dev/null || true
done

# Copy the data README if present
cp /app/data/README.md /logs/verifier/data_readme.md 2>/dev/null || true

echo "(data-script: findings are in the script(s) written and the output; eval.py reads it)" > /logs/verifier/note.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Who you are
{{{{PERSONA}}}}

# What you need to do

You have a dataset and a transformation goal. Your job is to:
1. **Examine the data** in `/app/data/`
2. **Write a one-off script** (Python, shell, whatever is fastest) to transform it
3. **Run the script** to produce the output
4. **Report what you created and what the output shows**

This is throwaway code — you're not saving it to production or committing it. You're just solving
a quick data problem.

## The data

**Format:** {data_format}
**Location:** `/app/data/`
**Description:** {sample}
**README:** `/app/data/README.md`

Read through the data first to understand its shape. Look at the column names, data types, and a
few sample rows.

## Your goal

{goal}

## How you work

1. **Explore the data**:
   ```bash
   cd /app/data
   # for CSV:
   head -20 *.csv
   # for JSON:
   jq '.' events.json | head -50
   # for Excel:
   python3 -c "import pandas as pd; print(pd.read_excel('data.xlsx').head())"
   ```

2. **Write a script** (Python or shell — pick the fastest). Save it to `/app/`:
   ```bash
   cat > /app/transform.py << 'EOF'
   import pandas as pd
   # your code here
   df = pd.read_csv('/app/data/input.csv')
   # transform it
   df.to_csv('/app/output.csv', index=False)
   EOF
   python3 /app/transform.py
   ```

3. **Check the output**:
   ```bash
   ls -lh /app/*.csv /app/*.json  # or whatever format
   head /app/output.csv  # or jq . /app/output.json
   ```

4. **Use Copilot CLI to help write or debug the script**:
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   copilot -p "write a Python script to transform this CSV by [your goal]" --yolo --model claude-haiku-4.5 --output-format json
   ```

5. **Report back**:
   - Did the script work? Show the first few lines of the output.
   - Did it do what you asked? Any edge cases or gotchas?
   - How long did it take to write?

## Verification

Once you've created the script and run it:
```bash
ls -lh /app/*.py /app/output* /app/*.csv /app/*.json 2>/dev/null
```
"""

README_TEMPLATE = """# Data Transform Task

## Data

- **Format:** {data_format}
- **Location:** `/app/data/`
- **Description:** {sample}

## Goal

{goal}

## Files

- Input data: `/app/data/` (see README.md in that directory)
- Your script: write to `/app/` (e.g., `/app/transform.py`)
- Output: write to `/app/output/` or `/app/output.*`
"""


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30] or "data-script"


FAMILY = "H-Sandbox"
SUBSKILL = "data-script"


def _write_case(
    out_dir: Path,
    data_format: str,
    goal: str,
    sample: str,
    name: str,
    data_content: str,
) -> Path:
    """Assemble one data-script task."""
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment" / "data").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Write the data file into environment/data/
    data_filename = f"data.{data_format.lower()}"
    (task_dir / "environment" / "data" / data_filename).write_text(data_content)

    # Write README into environment/data/
    (task_dir / "environment" / "data" / "README.md").write_text(
        f"# Data\n\nInput file: `{data_filename}`\n\n{sample}\n"
    )

    # Write rubric
    (task_dir / "environment" / "rubric.json").write_text(
        json.dumps(DATA_SCRIPT_RUBRIC, indent=1)
    )

    # Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE_TEMPLATE)

    # instruction.md
    (task_dir / "instruction.md").write_text(
        INSTRUCTION.format(
            data_format=data_format.upper(),
            sample=sample,
            goal=goal,
        )
    )

    # task.toml
    desc = f"Data script: {goal[:60]}"[:200].replace('"', "'")
    (task_dir / "task.toml").write_text(TASK_TOML.format(name=name, description=desc))

    # tests/test.sh collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    # Copy README to task root for reference
    (task_dir / "README.md").write_text(
        README_TEMPLATE.format(
            data_format=data_format.upper(),
            sample=sample,
            goal=goal,
        )
    )

    print(f"[build_data_script] {goal[:50]}... -> {task_dir}")
    return task_dir


def build(
    out_dir: Path,
    data_format: str,
    goal: str,
    sample: str,
    name: str | None,
    data_content: str,
) -> list[Path]:
    """Create one data-script task from a data spec."""
    made = []
    nm = name or f"data-{slugify(goal)[:20]}"
    made.append(
        _write_case(out_dir, data_format, goal, sample, nm, data_content)
    )
    print(f"[build_data_script] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return made


def _synth_data(data_format: str) -> str:
    """A small, well-formed sample dataset for the given format.

    Used when no real --data-file is supplied (or the planner pointed at a path that does
    not exist). The shape is generic — a few rows with a mix of categorical + numeric +
    timestamp columns — so it supports the typical H2 goals (filter/aggregate/transform)
    without depending on any particular repo's fixtures.
    """
    rows = [
        ("2026-01-03", "north", "login", 12, 4.5),
        ("2026-01-03", "south", "purchase", 3, 19.0),
        ("2026-01-04", "north", "purchase", 7, 42.5),
        ("2026-01-04", "east", "login", 9, 1.0),
        ("2026-01-05", "south", "refund", 1, -19.0),
        ("2026-01-05", "north", "login", 15, 0.0),
    ]
    cols = ("date", "region", "event", "count", "amount")
    fmt = data_format.lower()
    if fmt in ("csv", "tsv", "txt"):
        sep = "\t" if fmt == "tsv" else ","
        lines = [sep.join(cols)]
        lines += [sep.join(str(c) for c in r) for r in rows]
        return "\n".join(lines) + "\n"
    # json
    return json.dumps([dict(zip(cols, r)) for r in rows], indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser(
        description="build One-off Data Script Harbor tasks (taxonomy H2)"
    )
    ap.add_argument(
        "--data-format",
        required=True,
        choices=["csv", "json", "tsv", "txt"],
        help="format of the input data",
    )
    ap.add_argument(
        "--goal",
        required=True,
        help="the transformation goal (what the user wants to accomplish)",
    )
    ap.add_argument(
        "--sample",
        required=True,
        help="a brief sample/description of the input data",
    )
    ap.add_argument(
        "--name",
        default=None,
        help="task name (defaults to data-<slugified-goal>)",
    )
    ap.add_argument(
        "--data-file",
        default=None,
        type=Path,
        help="path to a real input data file. Optional: if omitted or the path does not "
             "exist, a small sample dataset is synthesized from --data-format so generation "
             "never depends on a repo happening to ship a matching fixture.",
    )
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    if args.data_file is not None and args.data_file.exists():
        data_content = args.data_file.read_text()
    else:
        # planner pointed at a non-existent path (common: it guesses repo fixtures that
        # aren't there) — synthesize a minimal but well-formed sample for the format so the
        # task still has a real data file to operate on.
        data_content = _synth_data(args.data_format)
    build(
        Path(args.out),
        args.data_format,
        args.goal,
        args.sample,
        args.name,
        data_content,
    )


if __name__ == "__main__":
    main()

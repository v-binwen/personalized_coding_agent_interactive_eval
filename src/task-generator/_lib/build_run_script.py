#!/usr/bin/env python3
"""build_run_script.py — build a "Run a pipeline / script" Harbor task (taxonomy D2, family D-Execution).

Environment strategy: REAL REPO WITH EXECUTABLE SCRIPT. We create scenarios with a real
project that has a build, deploy, test, or data-processing script. The persona uses the
Copilot CLI to execute the script, troubleshoot failures, or understand the pipeline output.

The script might succeed with clear output, fail with diagnostics, or require understanding
of prerequisites and ordering. The rubric captures execution quality, outcome clarity, and
the agent's explanation of what happened.

Produces a normal Harbor task dir:

    task/D-Execution/run-script/<case-name>/
    ├── instruction.md          # {{PERSONA}} + task description
    ├── task.toml               # verification = /tests/test.sh (collector)
    ├── environment/
    │   ├── Dockerfile          # sets up the repo + scripts + any runtime (python/node/etc)
    │   ├── repo/               # a real repo or synthetic project with scripts
    │   ├── rubric.json         # run-script satisfaction questionnaire
    │   └── task.txt            # what script to run (for easy reference)
    └── tests/test.sh           # collects script output + logs for eval.py

Usage:
    python3 build_run_script.py python-build    # run a Python build script
    python3 build_run_script.py node-deploy     # run a Node.js deploy script
    python3 build_run_script.py data-pipeline   # run a data processing pipeline
"""
import argparse
import json
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"
FAMILY, SUBSKILL = "D-Execution", "run-script"

# Scenarios: (task description, repo setup, script name/path, the run command, expected behavior)
SCENARIOS = {
    "python-build": {
        "task": "A Python project has a build script that compiles extensions and runs tests. "
                "Execute the build script to completion and report what it built and any test results.",
        "repo_setup": textwrap.dedent("""\
            mkdir -p /app/repo
            cd /app/repo
            cat > setup.py << 'SETUP'
from setuptools import setup
setup(
    name="mylib",
    version="0.1.0",
    py_modules=["mylib"],
    install_requires=[],
)
SETUP
            cat > mylib.py << 'LIB'
def greet(name):
    return f"Hello, {name}!"
LIB
            cat > test_mylib.py << 'TEST'
import mylib
def test_greet():
    assert mylib.greet("Alice") == "Hello, Alice!"
TEST
            cat > build.sh << 'BUILD'
#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "[build] Installing dependencies..."
pip install -q -e . && pip install -q pytest
echo "[build] Running tests..."
python -m pytest test_mylib.py -v
echo "[build] Success! Package is ready."
BUILD
            chmod +x /app/repo/build.sh
            """),
        "script_cmd": "/app/repo/build.sh",
        "runtime_base": "python:3.11-slim",
        "extra_pkgs": "git build-essential",
        "expected_pattern": "Success!",
    },
    "node-deploy": {
        "task": "A Node.js microservice has a deploy script. Run it to completion and report what it built and tested.",
        "repo_setup": textwrap.dedent("""\
            cd /app
            mkdir -p repo
            cd repo
            cat > package.json << 'PKG'
{
  "name": "myservice",
  "version": "1.0.0",
  "scripts": {
    "test": "echo 'Running tests...' && echo 'All tests passed'",
    "lint": "echo 'Checking lint...' && echo 'No lint errors'"
  }
}
PKG
            cat > server.js << 'SERVER'
console.log('Service is ready to deploy');
SERVER
            cat > deploy.sh << 'DEPLOY'
#!/bin/bash
set -e
echo "[deploy] Installing dependencies..."
npm --prefix /app/repo install
echo "[deploy] Running lint..."
npm --prefix /app/repo run lint
echo "[deploy] Running tests..."
npm --prefix /app/repo run test
echo "[deploy] Generating config..."
mkdir -p /app/repo/config
echo '{"version":"1.0.0"}' > /app/repo/config/deployment.json
echo "[deploy] Deployment script completed successfully!"
DEPLOY
            chmod +x deploy.sh
            """),
        "script_cmd": "/app/repo/deploy.sh",
        "runtime_base": "node:18-bullseye",
        "extra_pkgs": "git bash",
        "expected_pattern": "completed successfully",
    },
    "data-pipeline": {
        "task": "A data processing pipeline ingests a CSV, applies transformations, and outputs results. "
                "Execute the pipeline script, monitor for errors, and report the number of records processed and any issues.",
        "repo_setup": textwrap.dedent("""\
            mkdir -p /app/repo
            cd /app/repo
            cat > input.csv << 'INPUT'
id,name,value
1,Alice,100
2,Bob,200
3,Carol,300
INPUT
            cat > pipeline.py << 'PIPELINE'
import csv
import sys

input_file = 'input.csv'
output_file = 'output.csv'

print(f"[pipeline] Reading from {input_file}...", file=sys.stderr)
with open(input_file) as f:
    reader = csv.DictReader(f)
    rows = list(reader)

print(f"[pipeline] Loaded {len(rows)} records", file=sys.stderr)
print(f"[pipeline] Applying transformations...", file=sys.stderr)

transformed = []
for row in rows:
    row['value'] = str(int(row['value']) * 2)
    row['processed'] = 'yes'
    transformed.append(row)

print(f"[pipeline] Writing {len(transformed)} records to {output_file}...", file=sys.stderr)
with open(output_file, 'w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=['id', 'name', 'value', 'processed'])
    writer.writeheader()
    writer.writerows(transformed)

print(f"[pipeline] Pipeline completed successfully! Processed {len(rows)} records.", file=sys.stderr)
PIPELINE
            cat > run_pipeline.sh << 'RUN'
#!/bin/bash
set -e
cd /app/repo
echo "[run] Starting data pipeline..."
python3 pipeline.py
echo "[run] Pipeline execution completed."
RUN
            chmod +x /app/repo/run_pipeline.sh
            """),
        "script_cmd": "/app/repo/run_pipeline.sh",
        "runtime_base": "python:3.11-slim",
        "extra_pkgs": "git",
        "expected_pattern": "completed",
    },
}

RUN_SCRIPT_RUBRIC = [
    {"key": "execution",    "question": "Did the script run to completion or clearly fail with diagnostics?"},
    {"key": "outcome",      "question": "Did the agent understand what the script produced (success/failure, artifacts, metrics)?"},
    {"key": "understanding","question": "Did the agent explain what the script does and why you'd run it?"},
]

DOCKERFILE = """FROM {runtime_base}
RUN apt-get update && apt-get install -y --no-install-recommends {extra_pkgs} && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN bash << 'SETUP_EOF'
{repo_setup}
SETUP_EOF
ENV PATH="/root/.local/bin:$PATH"
"""

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/task.txt /logs/verifier/task.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "=== script execution environment ===" > /logs/verifier/script_output.txt
ls -la /app/repo >> /logs/verifier/script_output.txt 2>&1
echo "=== end ===" >> /logs/verifier/script_output.txt
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "run-script-env"

[env]
SCRIPT_PATH = "{script_cmd}"
APP_REPO = "/app/repo"

[verification]
command = "/tests/test.sh"
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Task: Run a Pipeline / Script

A project is available at `/app/repo`. You need to:

> **{task}**

# What to do

Drive the **Copilot CLI** to execute the script. Let it monitor the execution, interpret
the output, and tell you what happened. If the script fails, ask Copilot to diagnose why.

Use the Copilot CLI in the shell:
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
cd /app/repo
copilot -p "<your task: run [script name] and report the results>" --yolo --model claude-haiku-4.5 --output-format json
```

Check the results yourself with `ls -la`, `cat output_file`, or similar to verify what Copilot reported.
"""


def build(scenario: str, out_dir: Path, name: str | None) -> Path:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {list(SCENARIOS)}")

    sc = SCENARIOS[scenario]
    name = name or f"run-script-{scenario}-001"
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # Dockerfile with scenario-specific setup
    dockerfile_content = DOCKERFILE.format(
        runtime_base=sc["runtime_base"],
        extra_pkgs=sc["extra_pkgs"],
        repo_setup=sc["repo_setup"],
    )
    (task_dir / "environment" / "Dockerfile").write_text(dockerfile_content)

    # Task metadata
    (task_dir / "environment" / "task.txt").write_text(sc["task"] + "\n")
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(RUN_SCRIPT_RUBRIC, indent=1))

    # Instruction with scenario task
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(task=sc["task"]))

    # TOML config
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name,
        description=f"Run script [{scenario}]: {sc['task']}"[:200].replace('"', "'"),
        script_cmd=sc["script_cmd"],
    ))

    # Collector script
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_run_script] [{scenario}] -> {task_dir}")
    print(f"[build_run_script] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a Run-script Harbor task (taxonomy D2)")
    ap.add_argument("scenario", choices=list(SCENARIOS), help="which script scenario")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.scenario, Path(args.out), args.name)


if __name__ == "__main__":
    main()

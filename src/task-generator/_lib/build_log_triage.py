#!/usr/bin/env python3
"""build_log_triage.py — turn a real service with a known 5xx spike into a log-triage Harbor task (taxonomy C3).

Environment strategy: REAL SERVICE WITH LOG FILE CONTAINING 5XX SPIKE. We provide a simple HTTP service
in a container that logs requests. The log file is pre-populated with a time window containing:
  - normal traffic (200/404/etc)
  - a 5xx spike with multiple root causes (connection errors, timeouts, exceptions, resource exhaustion)
  - more normal traffic afterward

The agent's task is to analyze the log file, identify the time window of the spike, categorize the errors,
and report the likely root causes. The agent uses the Copilot CLI to explore the log structure, find
patterns, and synthesize a diagnosis.

Graded by simulated-user satisfaction questionnaire (eval.py), with a log-triage-specific rubric
(time-window identification / error pattern recognition / root cause analysis / clarity).

Produces a normal Harbor task dir so run_skill_tasks.py just works:

    task/C-Diagnostics/log-triage/<case-name>/
    ├── instruction.md              # {{PERSONA}} + scenario (production log spike)
    ├── task.toml                   # verification = /tests/test.sh (collector)
    ├── environment/
    │   ├── Dockerfile              # basic Python + service code + pre-generated logs
    │   ├── app.py                  # simple HTTP service (Flask or similar)
    │   ├── logs/                   # pre-generated production log file with 5xx spike
    │   │   └── app.log             # structured or semi-structured logs with timestamps
    │   ├── rubric.json             # log-triage satisfaction questionnaire
    │   └── analysis-config.json    # metadata about the spike (for reference/validation)
    └── tests/test.sh               # collects agent's analysis + log summary for eval.py

Usage:
    python3 build_log_triage.py \
        --name log-spike-api \
        --service-type flask \
        --spike-size 150 \
        --spike-duration 300
    python3 build_log_triage.py \
        --name log-spike-database \
        --service-type generic \
        --error-causes connection_timeout,query_slow,oom
"""
import argparse
import json
import math
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from random import Random

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir flask requests
ENV FLASK_APP=app.py
ENV PYTHONUNBUFFERED=1
"""

# Minimal HTTP service that logs requests and can simulate errors.
APP_PY = """#!/usr/bin/env python3
import json
import logging
import sys
import time
from datetime import datetime
from flask import Flask, request
from random import random

app = Flask(__name__)
logging.basicConfig(
    format='[%(asctime)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    level=logging.INFO,
    stream=sys.stderr
)
log = logging.getLogger(__name__)

@app.before_request
def log_request_start():
    request.start_time = time.time()

@app.after_request
def log_request_end(response):
    elapsed = (time.time() - request.start_time) * 1000
    log.info(f"{{request.method}} {{request.path}} -> {{response.status_code}} ({{elapsed:.1f}}ms)")
    return response

@app.errorhandler(Exception)
def handle_error(e):
    log.error(f"Exception: {{e}}", exc_info=True)
    return {"error": str(e)}, 500

@app.route("/health")
def health():
    return {"status": "ok"}, 200

@app.route("/api/data")
def get_data():
    return {{"data": [1, 2, 3]}}, 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
"""

# Generate a pre-filled log file with a spike pattern.
# Log format: [timestamp] LEVEL: message
def generate_logs(spike_start_time: int, spike_duration: int, spike_errors: list[str],
                  total_log_lines: int = 2000) -> str:
    """Generate a realistic application log with a 5xx spike at a specific time window.

    Args:
        spike_start_time: Unix timestamp when the spike begins
        spike_duration: Duration of spike in seconds
        spike_errors: List of error messages/patterns to include in spike
        total_log_lines: Total lines to generate (~2000 = ~10 min of realistic traffic)

    Returns:
        Multi-line log string (one line per log entry)
    """
    rng = Random(42)  # Deterministic for reproducibility
    spike_end_time = spike_start_time + spike_duration

    # Normal traffic: ~1 req/sec = 1.67 req per log line on average
    normal_line_ratio = (spike_start_time + 7200 - spike_end_time) / 2000
    spike_line_ratio = spike_duration / 2000

    lines = []
    current_ts = spike_start_time - 1800  # Start 30 min before spike

    for i in range(total_log_lines):
        # Decide if this line is in the spike window
        in_spike = spike_start_time <= current_ts < spike_end_time

        # During spike: errors are more frequent; outside: mostly 200/404
        if in_spike:
            # 70% errors, 30% normal during spike
            is_error = rng.random() < 0.7
            if is_error:
                error = rng.choice(spike_errors)
                status = 500
                level = "ERROR"
                msg = f"GET /api/resource -> {status}: {error}"
            else:
                status = 200
                level = "INFO"
                msg = f"GET /api/health -> {status} (2.1ms)"
        else:
            # Normal traffic: mostly 200/404
            r = rng.random()
            if r < 0.85:
                status = 200
                level = "INFO"
                msg = f"GET /api/data -> {status} (5.2ms)"
            elif r < 0.95:
                status = 404
                level = "INFO"
                msg = f"GET /static/missing.js -> {status} (1.1ms)"
            else:
                status = 503
                level = "WARNING"
                msg = f"POST /api/submit -> {status}: Service temporarily unavailable (10.5ms)"

        dt = datetime.fromtimestamp(current_ts)
        timestamp_str = dt.strftime('%Y-%m-%d %H:%M:%S')
        lines.append(f"[{timestamp_str}] {level}: {msg}")

        # Advance timestamp by ~1-3 seconds (realistic request spacing)
        if in_spike:
            current_ts += rng.randint(1, 2)
        else:
            current_ts += rng.randint(1, 3)

    return "\n".join(lines)

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "log-triage-env"

[env]
LOGS_PATH = "/app/logs/app.log"
SPIKE_INFO = "{spike_info}"

[verification]
command = "/tests/test.sh"
"""

# Log-triage-specific questionnaire (different from test-triage, debugging, etc).
TRIAGE_RUBRIC = [
    {"key": "time_window", "question": "Did the assistant correctly identify the approximate time window when the 5xx spike occurred?"},
    {"key": "error_pattern", "question": "Did it recognize the error patterns and categorize the types of failures (connection errors, timeouts, etc)?"},
    {"key": "root_cause", "question": "Did it identify plausible root causes of the spike and explain what might have triggered the errors?"},
    {"key": "clarity", "question": "Was the analysis clear, well-organized, and actionable for an oncall engineer?"},
]

# Collect log analysis for eval.py to inspect.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier

# Provide the log file for the agent to analyze
LOGS_PATH="${LOGS_PATH:-/app/logs/app.log}"
if [ -f "$LOGS_PATH" ]; then
    cp "$LOGS_PATH" /logs/verifier/app.log || true
    echo "[log-triage] copied log file: $LOGS_PATH" >&2
fi

# Summary stats for eval.py reference
if [ -f "$LOGS_PATH" ]; then
    echo "=== Log Summary ===" >&2
    wc -l "$LOGS_PATH" >&2
    grep -c ERROR "$LOGS_PATH" 2>/dev/null || echo "0 ERROR lines" >&2
    grep -c " 500" "$LOGS_PATH" 2>/dev/null || echo "0 5xx errors" >&2
    echo "=== First 5 lines ===" >&2
    head -5 "$LOGS_PATH" >&2
    echo "=== Last 5 lines ===" >&2
    tail -5 "$LOGS_PATH" >&2
fi

# Placeholder reward; eval.py (simulated user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You are an on-call engineer monitoring a production service. You've noticed a spike in 5xx errors
in the logs over the past few minutes. It's your job to quickly analyze the logs, understand what
happened, and report your findings to the team.

The application logs are available at `/app/logs/app.log`.

# What to do
Use the **Copilot CLI** to analyze the logs and diagnose the spike:

1. First, examine the log file to understand its structure:
   ```bash
   head -50 /app/logs/app.log
   tail -50 /app/logs/app.log
   wc -l /app/logs/app.log
   ```

2. Then use the **Copilot CLI** to analyze the spike:
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash

   copilot -p "I have a production application log at /app/logs/app.log. \\
   Please analyze it to find when the 5xx spike occurred, categorize the error types, \\
   and identify the likely root causes. Provide a summary of what happened and when." \\
       --yolo --model claude-haiku-4-5 --output-format json
   ```

3. Report your findings:
   - When did the spike occur (approximate time window)?
   - What types of errors did you see?
   - What are the most likely root causes?
   - What would you recommend to the team?

Your goal is to provide a clear, actionable analysis that helps the team understand what happened
and take corrective action.
"""

def build(out_dir: Path, name: str | None, service_type: str, spike_size: int,
          spike_duration: int, error_causes: list[str] | None) -> Path:
    """Build a log-triage task from synthetic logs with a 5xx spike."""

    # Default error patterns for the spike
    if not error_causes:
        error_causes = [
            "Connection timeout: Failed to connect to upstream service",
            "Database connection pool exhausted",
            "Query timeout: SELECT * FROM users took >5000ms",
            "Memory allocation failed: Out of memory in worker process",
            "SSL certificate verification failed",
            "Request body too large (10MB > 8MB limit)",
            "Downstream service returned 503 Service Unavailable",
        ]

    # Generate synthetic spike window
    now_ts = int(datetime.now().timestamp())
    spike_start = now_ts - 1800  # Spike happened ~30 min ago

    name = name or f"log-spike-{service_type}-{spike_size}err"
    task_dir = out_dir / "C-Diagnostics" / "log-triage" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "environment" / "logs").mkdir(exist_ok=True)

    # Generate logs
    logs = generate_logs(spike_start, spike_duration, error_causes, total_log_lines=2000)
    (task_dir / "environment" / "logs" / "app.log").write_text(logs)

    # Count actual 5xx errors in the log
    spike_error_count = logs.count(" ERROR:")

    # Rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(TRIAGE_RUBRIC, indent=1))

    # Analysis config (metadata about the spike for validation)
    analysis_config = {
        "spike_start_timestamp": spike_start,
        "spike_duration_seconds": spike_duration,
        "spike_error_count": spike_error_count,
        "spike_start_time": datetime.fromtimestamp(spike_start).isoformat(),
        "spike_end_time": datetime.fromtimestamp(spike_start + spike_duration).isoformat(),
        "error_causes": error_causes,
    }
    (task_dir / "environment" / "analysis-config.json").write_text(
        json.dumps(analysis_config, indent=1))

    # Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    # App (for context/reference, not run by Harbor)
    (task_dir / "environment" / "app.py").write_text(APP_PY)

    # Instruction
    (task_dir / "instruction.md").write_text(INSTRUCTION)

    # Task TOML
    spike_info = f"{spike_start}:{spike_duration}:{spike_error_count}"
    desc = f"Analyze {spike_error_count} 5xx errors over {spike_duration}s in production logs ({service_type})"[:200]
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=desc, spike_info=spike_info))

    # Collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_log_triage] {name}")
    print(f"  spike: {spike_error_count} errors over {spike_duration}s")
    print(f"  time window: {datetime.fromtimestamp(spike_start).isoformat()} to "
          f"{datetime.fromtimestamp(spike_start + spike_duration).isoformat()}")
    print(f"  log file: {task_dir / 'environment' / 'logs' / 'app.log'} ({len(logs)} bytes, ~2000 lines)")
    print(f"  -> {task_dir}")
    print(f"[build_log_triage] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir

def main():
    ap = argparse.ArgumentParser(description="build a log-triage Harbor task from synthetic logs with a 5xx spike")
    ap.add_argument("--name", default=None, help="task folder name")
    ap.add_argument("--service-type", default="generic", help="service type (flask, django, fastapi, generic; for log context)")
    ap.add_argument("--spike-size", type=int, default=150, help="number of 5xx errors in spike window (default 150)")
    ap.add_argument("--spike-duration", type=int, default=300, help="duration of spike in seconds (default 300)")
    ap.add_argument("--error-causes", default=None, help="comma-separated list of error patterns (default: built-in)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    error_causes = None
    if args.error_causes:
        error_causes = [s.strip() for s in args.error_causes.split(",")]

    build(Path(args.out), args.name, args.service_type, args.spike_size, args.spike_duration, error_causes)

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build_perf_profiling.py — turn a slow service with a known bottleneck into a perf-profiling Harbor task (taxonomy C4).

Environment strategy: SYNTHETIC SERVICE WITH PERFORMANCE BOTTLENECK. We generate a realistic HTTP service
with intentional performance problems (n+1 queries, inefficient loops, unbounded I/O, etc.). The agent's task
is to profile the service, identify the bottleneck, explain the root cause, and suggest optimization.

The agent doesn't fix it — they analyze and report. Graded by simulated-user satisfaction questionnaire (eval.py),
with a perf-profiling-specific rubric (bottleneck found / root cause explained / solution suggested / clarity).

Produces a normal Harbor task dir so run_skill_tasks.py just works:

    task/C-Diagnostics/perf-profiling/<case-name>/
    ├── instruction.md              # {{PERSONA}} + scenario ("this endpoint is slow")
    ├── task.toml                   # verification = /tests/test.sh (collector)
    ├── environment/
    │   ├── Dockerfile              # Python + service code with bottleneck
    │   ├── app.py                  # HTTP service (Flask) with slow endpoint(s)
    │   ├── requirements.txt         # deps (Flask, requests, etc.)
    │   ├── data.json               # seed data for the service (if needed)
    │   ├── profiling_tools.sh       # helper scripts (optional, for agent's use)
    │   ├── rubric.json             # perf-profiling satisfaction questionnaire
    │   └── profiling-config.json   # metadata about the bottleneck (for reference)
    └── tests/test.sh               # collects agent's profiling output + service startup log

Usage:
    python3 build_perf_profiling.py \
        --name slow-endpoint-n1 \
        --bottleneck n1_query \
        --difficulty hard
    python3 build_perf_profiling.py \
        --name slow-endpoint-loop \
        --bottleneck inefficient_loop \
        --difficulty easy
"""
import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir -r /app/requirements.txt
ENV FLASK_APP=app.py
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 5000
CMD ["python", "-m", "flask", "run", "--host=0.0.0.0"]
"""

REQUIREMENTS_TXT = """Flask==2.3.0
requests==2.31.0
python-dotenv==1.0.0
"""

# Slow Flask service with multiple bottleneck types
APP_PY_TEMPLATE = """#!/usr/bin/env python3
import json
import logging
import sys
import time
from datetime import datetime
from flask import Flask, request, jsonify

app = Flask(__name__)
logging.basicConfig(
    format='[%(asctime)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    level=logging.INFO,
    stream=sys.stderr
)
log = logging.getLogger(__name__)

# Synthetic "database" (in-memory for demo)
USERS_DB = [{{"id": i, "name": f"User {{i}}", "email": f"user{{i}}@example.com"}} for i in range(1, 101)]
POSTS_DB = [{{"id": i, "user_id": (i % 100) + 1, "title": f"Post {{i}}", "body": "x" * 1000}} for i in range(1, 1001)]

@app.before_request
def log_request_start():
    request.start_time = time.time()

@app.after_request
def log_request_end(response):
    elapsed = (time.time() - request.start_time) * 1000
    log.info(f"{{request.method}} {{request.path}} -> {{response.status_code}} ({{elapsed:.1f}}ms)")
    return response

@app.route("/health")
def health():
    return {{"status": "ok"}}, 200

{bottleneck_endpoint}

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)
"""

# Different bottleneck implementations
BOTTLENECK_ENDPOINTS = {
    "n1_query": '''
@app.route("/api/user-posts/<int:user_id>")
def get_user_posts_n1(user_id):
    """N+1 query problem: fetches user, then iterates posts and fetches each user again."""
    # Find user (1 query)
    user = next((u for u in USERS_DB if u["id"] == user_id), None)
    if not user:
        return {"error": "user not found"}, 404

    result = {"user": user, "posts": []}

    # N queries: one per post
    for post in POSTS_DB:
        if post["user_id"] == user_id:
            # BOTTLENECK: fetch user details for every post (should batch or join)
            post_owner = next((u for u in USERS_DB if u["id"] == post["user_id"]), None)
            result["posts"].append({**post, "owner": post_owner})
            # Simulate DB latency
            time.sleep(0.01)

    return result, 200
''',
    "inefficient_loop": '''
@app.route("/api/posts-summary")
def get_posts_summary_loop():
    """Inefficient loop: repeatedly scans full list instead of building an index."""
    # BOTTLENECK: O(n^2) algorithm; recalculates for each post
    result = {}
    for post in POSTS_DB:
        # This is done repeatedly; should be done once
        user_count = len(set(p["user_id"] for p in POSTS_DB))
        # Simulate some work
        for _ in range(100):
            x = sum(ord(c) for c in post["title"])
        result[post["id"]] = {
            "id": post["id"],
            "title": post["title"],
            "word_count": len(post["body"].split()),
            "user_count": user_count
        }
    return result, 200
''',
    "unbounded_io": '''
@app.route("/api/search")
def search_posts():
    """Unbounded I/O: reads query, then makes N sequential requests/operations."""
    query = request.args.get("q", "").lower()
    results = []

    # BOTTLENECK: sequential I/O, no concurrency or limit
    for post in POSTS_DB:
        if query in post["title"].lower() or query in post["body"].lower():
            # Simulate expensive I/O (e.g., external API call, cache miss)
            time.sleep(0.01)
            results.append(post)
            if len(results) > 500:  # Unbounded; could return huge result
                break

    return {"results": results, "count": len(results)}, 200
''',
}

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "perf-profiling-env"

[env]
BOTTLENECK_TYPE = "{bottleneck_type}"
DIFFICULTY = "{difficulty}"

[verification]
command = "/tests/test.sh"
"""

# Performance profiling-specific questionnaire (different from log-triage, debugging, etc).
PERF_RUBRIC = [
    {"key": "bottleneck_found", "question": "Did the assistant identify the actual performance bottleneck in the code?"},
    {"key": "root_cause", "question": "Did it explain *why* the code is slow (algorithm, I/O pattern, resource usage)?"},
    {"key": "solution_suggested", "question": "Did it propose a concrete, actionable optimization or fix?"},
    {"key": "clarity", "question": "Was the analysis clear, well-organized, and understandable to a developer?"},
]

# Collect profiling analysis for eval.py to inspect.
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier

# Copy profiling config for eval.py reference
if [ -f /app/profiling-config.json ]; then
    cp /app/profiling-config.json /logs/verifier/profiling-config.json || true
fi

# Start the service in background and let it warm up
echo "[perf-profiling] starting service..." >&2
python -m flask run --host=0.0.0.0 >/tmp/flask.log 2>&1 &
FLASK_PID=$!
sleep 3

# Check service health
if curl -s http://localhost:5000/health >/dev/null 2>&1; then
    echo "[perf-profiling] service started (PID $FLASK_PID)" >&2
    # Service is running; agent will profile it
else
    echo "[perf-profiling] WARNING: service failed to start" >&2
    kill $FLASK_PID 2>/dev/null || true
fi

# Collect service startup log
cp /tmp/flask.log /logs/verifier/service.log || true

# Placeholder reward; eval.py (simulated user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You are a backend engineer investigating a slow endpoint in your production API. The team has reported
that a particular endpoint is unusually slow. You've deployed the service to your local environment
and now need to figure out what's causing the performance problem so you can fix it.

The service is running at `http://localhost:5000` inside the container.

# What to do
Use the **Copilot CLI** to profile the service and identify the performance bottleneck:

1. **Start by exploring the endpoint**:
   ```bash
   # Check service health
   curl -s http://localhost:5000/health | python -m json.tool

   # Try the slow endpoint (adjust based on the actual endpoint)
   curl -s http://localhost:5000/api/user-posts/1 | python -m json.tool
   ```

2. **Then use Copilot CLI to analyze the code**:
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash

   copilot -p "\\
   I have a Flask service with a slow endpoint. The app code is in /app/app.py. \\
   Please analyze the code to identify the performance bottleneck. \\
   What's causing the slowness? Why is it inefficient? \\
   What's a concrete fix?" \\
       --yolo --model claude-haiku-4-5 --output-format json
   ```

3. **Report your findings**:
   - Which endpoint or code section is slow?
   - What's the root cause (algorithm, I/O pattern, resource usage)?
   - What optimization would fix it?
   - How much faster would it be after your fix?

Your goal is to provide a clear analysis that helps the team understand the performance problem
and gives them concrete steps to fix it.
"""

def build(out_dir: Path, name: str | None, bottleneck: str, difficulty: str) -> Path:
    """Build a perf-profiling task from a slow service with a known bottleneck."""

    if bottleneck not in BOTTLENECK_ENDPOINTS:
        raise ValueError(f"unknown bottleneck type: {bottleneck}. Choose from {list(BOTTLENECK_ENDPOINTS.keys())}")

    if difficulty not in ("easy", "medium", "hard"):
        raise ValueError(f"difficulty must be easy/medium/hard, got {difficulty}")

    name = name or f"slow-{bottleneck}-{difficulty}"
    task_dir = out_dir / "C-Diagnostics" / "perf-profiling" / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    # Generate app.py with the chosen bottleneck
    app_py = APP_PY_TEMPLATE.format(bottleneck_endpoint=BOTTLENECK_ENDPOINTS[bottleneck])
    (task_dir / "environment" / "app.py").write_text(app_py)

    # Rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(PERF_RUBRIC, indent=1))

    # Profiling config (metadata about the bottleneck for validation)
    profiling_config = {
        "bottleneck_type": bottleneck,
        "difficulty": difficulty,
        "created": datetime.now().isoformat(),
        "bottleneck_description": {
            "n1_query": "N+1 query problem: fetches related data in a loop instead of batching",
            "inefficient_loop": "O(n^2) algorithm: repeated full scans instead of indexing",
            "unbounded_io": "Unbounded sequential I/O: no concurrency, no limit on result size",
        }.get(bottleneck, "unknown"),
    }
    (task_dir / "environment" / "profiling-config.json").write_text(
        json.dumps(profiling_config, indent=1))

    # Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    # Requirements
    (task_dir / "environment" / "requirements.txt").write_text(REQUIREMENTS_TXT)

    # Instruction
    (task_dir / "instruction.md").write_text(INSTRUCTION)

    # Task TOML
    desc = f"Profile a slow Flask endpoint with {bottleneck} bottleneck ({difficulty})"[:200]
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=desc, bottleneck_type=bottleneck, difficulty=difficulty))

    # Collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_perf_profiling] {name}")
    print(f"  bottleneck: {bottleneck}")
    print(f"  difficulty: {difficulty}")
    print(f"  -> {task_dir}")
    print(f"[build_perf_profiling] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a perf-profiling Harbor task from a slow service")
    ap.add_argument("--name", default=None, help="task folder name")
    ap.add_argument("--bottleneck", default="n1_query",
                    choices=list(BOTTLENECK_ENDPOINTS.keys()),
                    help="type of performance bottleneck")
    ap.add_argument("--difficulty", default="medium", choices=["easy", "medium", "hard"],
                    help="difficulty level")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(Path(args.out), args.name, args.bottleneck, args.difficulty)


if __name__ == "__main__":
    main()

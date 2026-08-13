#!/usr/bin/env python3
"""build_flaky_test_diagnosis.py — turn a test suite with intermittent failures into a flaky-test diagnosis Harbor task (taxonomy C5).

Environment strategy: REAL TEST SUITE WITH FLAKY TESTS. We generate a realistic Python project with a test
suite that fails intermittently due to:
  - Timing issues (sleep/timeout sensitivity)
  - Race conditions (non-deterministic execution order)
  - Randomness (not seeded)
  - External state (order-dependent test fixtures)
  - Resource limits (connections, files, memory)

The agent's task is to run the tests multiple times, observe the flakiness, identify the root cause
(timing sensitivity, race condition, unseeded random, fixture state, etc.), and suggest a fix. The agent
uses the Copilot CLI to explore the test code, run tests, analyze failures, and synthesize a diagnosis.

Graded by simulated-user satisfaction questionnaire (eval.py), with a flaky-test-diagnosis-specific rubric
(reproducibility recognition / root cause analysis / solution quality / clarity).

Produces a normal Harbor task dir so run_skill_tasks.py just works:

    task/C-Diagnostics/flaky-test-diagnosis/<case-name>/
    ├── instruction.md              # {{PERSONA}} + scenario ("some tests fail intermittently")
    ├── task.toml                   # verification = /tests/test.sh (collector)
    ├── environment/
    │   ├── Dockerfile              # Python + project with flaky tests
    │   ├── src/
    │   │   ├── app.py              # simple module with the issue
    │   │   └── helpers.py          # util functions (maybe flaky)
    │   ├── tests/
    │   │   ├── __init__.py
    │   │   └── test_*.py           # test suite with intermittent failures
    │   ├── requirements.txt         # pytest, pytest-xdist, requests, etc.
    │   ├── pytest.ini              # pytest config
    │   ├── rubric.json             # flaky-test-diagnosis satisfaction questionnaire
    │   └── flakiness-config.json   # metadata about the root cause (for reference)
    └── tests/test.sh               # runs the test suite multiple times, collects results

Usage:
    python3 build_flaky_test_diagnosis.py \
        --name flaky-cache-concurrency \
        --flakiness timing_race \
        --difficulty hard
    python3 build_flaky_test_diagnosis.py \
        --name flaky-unseeded-random \
        --flakiness unseeded_random \
        --difficulty easy
"""
import argparse
import json
import subprocess
import textwrap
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
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
"""

REQUIREMENTS_TXT = """pytest==7.4.0
pytest-xdist==3.3.1
requests==2.31.0
"""

# Flaky test suite templates (different root causes)
FLAKINESS_SOURCES = {
    "timing_race": {
        "app_py": '''"""App with a race condition: concurrent access without locking."""
import threading
import time

counter = 0
lock = threading.Lock()

def increment_unsafe():
    """Increment counter without locking (race condition)."""
    global counter
    temp = counter
    time.sleep(0.0001)  # simulate work
    counter = temp + 1

def get_counter():
    return counter

def reset_counter():
    global counter
    counter = 0
''',
        "test_py": '''"""Tests that fail intermittently due to race conditions."""
import pytest
import threading
import sys
sys.path.insert(0, '/app/src')
from app import increment_unsafe, get_counter, reset_counter

def test_concurrent_increments():
    """This test fails intermittently due to race condition in increment_unsafe."""
    reset_counter()
    threads = []
    for i in range(10):
        t = threading.Thread(target=increment_unsafe)
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    # Expected 10, but race condition means we get less
    result = get_counter()
    assert result == 10, f"Expected 10, got {result}"

def test_counter_increments_basic():
    """Simple test without threading (usually passes)."""
    reset_counter()
    increment_unsafe()
    increment_unsafe()
    assert get_counter() == 2
''',
        "description": "Race condition in concurrent counter increment",
        "root_cause": "Threading race condition in increment_unsafe() without lock",
        "fix_hint": "Use threading.Lock() to protect counter updates",
    },
    "unseeded_random": {
        "app_py": '''"""App with unseeded random values."""
import random

def shuffle_list(items):
    """Shuffle a list (uses unseeded random)."""
    shuffled = items.copy()
    random.shuffle(shuffled)
    return shuffled

def pick_random_index(length):
    """Pick a random index (unseeded)."""
    return random.randint(0, length - 1)

def generate_id():
    """Generate a random ID."""
    return random.randint(1000, 9999)
''',
        "test_py": '''"""Tests that fail intermittently due to unseeded random."""
import pytest
import sys
sys.path.insert(0, '/app/src')
from app import shuffle_list, pick_random_index, generate_id

def test_shuffle_deterministic():
    """Fails when random.shuffle produces different result (not seeded)."""
    items = list(range(10))
    result = shuffle_list(items)
    # Expects a specific order (only works if random is seeded consistently)
    expected = [5, 2, 8, 1, 9, 0, 3, 7, 4, 6]
    assert result == expected, f"Expected {expected}, got {result}"

def test_random_id_in_range():
    """This usually passes, but flakes if pick_random_index returns out-of-range."""
    idx = pick_random_index(10)
    assert 0 <= idx < 10, f"Index {idx} out of range"

    _id = generate_id()
    assert 1000 <= _id <= 9999, f"ID {_id} out of range"
''',
        "description": "Unseeded random values in shuffle/generation",
        "root_cause": "Tests rely on random.shuffle() without seeding; randomness causes flakiness",
        "fix_hint": "Use random.seed() in fixtures or use random.Random(seed=42)",
    },
    "external_state": {
        "app_py": '''"""App that depends on order-dependent fixtures."""
import tempfile
import os

_temp_dir = None

def setup_temp_dir():
    """Set up a temporary directory (order-dependent)."""
    global _temp_dir
    _temp_dir = tempfile.mkdtemp()
    return _temp_dir

def cleanup_temp_dir():
    """Clean up temp directory."""
    global _temp_dir
    if _temp_dir and os.path.exists(_temp_dir):
        import shutil
        shutil.rmtree(_temp_dir)
    _temp_dir = None

def write_file(name, content):
    """Write to temp directory (fails if setup not called)."""
    if not _temp_dir:
        raise RuntimeError("Temp dir not initialized")
    path = os.path.join(_temp_dir, name)
    with open(path, 'w') as f:
        f.write(content)
    return path

def read_file(name):
    """Read from temp directory."""
    if not _temp_dir:
        raise RuntimeError("Temp dir not initialized")
    path = os.path.join(_temp_dir, name)
    with open(path, 'r') as f:
        return f.read()
''',
        "test_py": '''"""Tests that fail intermittently due to test order dependency."""
import pytest
import sys
sys.path.insert(0, '/app/src')
from app import setup_temp_dir, cleanup_temp_dir, write_file, read_file

# Note: No setup/teardown — tests assume specific execution order

def test_write_config():
    """Fails if setup_temp_dir was not called by a prior test."""
    try:
        write_file("config.txt", "debug=true")
        assert True
    except RuntimeError:
        pytest.fail("Temp dir not initialized")

def test_read_config():
    """Depends on test_write_config() running first."""
    try:
        content = read_file("config.txt")
        assert "debug=true" in content
    except FileNotFoundError:
        pytest.fail("config.txt not found (test_write_config ran first?)")

def test_isolation():
    """This should pass independently but may fail if prior tests polluted state."""
    setup_temp_dir()
    write_file("isolated.txt", "isolated")
    content = read_file("isolated.txt")
    assert content == "isolated"
    cleanup_temp_dir()
''',
        "description": "Test order dependency and missing fixture setup/teardown",
        "root_cause": "Tests are order-dependent; no setup/teardown means prior test state bleeds into subsequent tests",
        "fix_hint": "Add pytest fixtures with proper setup/teardown or use pytest autouse fixtures",
    },
    "timeout_sensitivity": {
        "app_py": '''"""App with timing-sensitive operations."""
import time

def slow_operation(duration=0.1):
    """Simulates a slow operation."""
    time.sleep(duration)
    return "done"

def concurrent_timeout_op():
    """Operation that times out if system is slow."""
    import threading
    result = []

    def work():
        time.sleep(0.05)  # Simulate work
        result.append("completed")

    t = threading.Thread(target=work)
    t.start()
    t.join(timeout=0.02)  # Timeout is too short if system is slow

    if t.is_alive():
        return "timeout"
    return "".join(result) if result else "failed"
''',
        "test_py": '''"""Tests that fail intermittently due to timing sensitivity."""
import pytest
import sys
sys.path.insert(0, '/app/src')
from app import slow_operation, concurrent_timeout_op

def test_slow_operation_completes():
    """Passes normally but may flake on slow CI systems."""
    result = slow_operation(duration=0.1)
    assert result == "done"

def test_concurrent_completes_in_time():
    """Fails if system is too slow (race against hardcoded timeout)."""
    result = concurrent_timeout_op()
    assert result == "completed", f"Expected 'completed', got '{result}'"
''',
        "description": "Hardcoded timeouts that are too short for slow systems",
        "root_cause": "Timing assumptions in tests (0.02s timeout vs 0.05s work); flakes on slow CI",
        "fix_hint": "Use adaptive timeouts (measure operation time, add margin) or pytest-timeout with generous buffer",
    },
}

PYTEST_INI = """[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = -v --tb=short
"""

INSTRUCTION_MD = """# Flaky Test Diagnosis Task

Your task is to **diagnose why tests fail intermittently** in this project.

## Scenario

You're a developer on a team. The test suite is flaking — some tests pass sometimes, fail sometimes. The CI pipeline is red-green unpredictably. Your job is to:

1. **Run the test suite multiple times** (at least 5–10 runs) to observe the flakiness pattern.
2. **Identify which tests are flaky** (record pass/fail history).
3. **Locate the root cause** in the test code and/or application code (timing issue, race condition, unseeded random, fixture dependency, etc.).
4. **Explain what's causing the flakiness** — be specific (e.g., "The counter increment is not atomic; two threads can read the same value simultaneously").
5. **Suggest a concrete fix** (e.g., "Add a lock around counter updates" or "Seed random with a fixture").

## What you have

- `/app/src/`: the application code
- `/app/tests/`: the test suite
- `/app/requirements.txt`: dependencies
- `/app/pytest.ini`: pytest configuration

Use the Copilot CLI to explore the code, run tests (`pytest tests/ -v`), analyze failures, and synthesize your diagnosis.

## What we're testing

This is a simulated evaluation: after you provide your diagnosis, a human will rate you on:
- **Reproducibility Recognition**: Did you identify the flakiness and understand it's not deterministic?
- **Root Cause Analysis**: Did you pinpoint the actual mechanism (timing, randomness, state, etc.)?
- **Solution Quality**: Is your proposed fix concrete and correct?
- **Clarity**: Was your explanation clear and well-organized?

---

**Persona context**: {{PERSONA}}
"""

RUBRIC_JSON = [
    {
        "key": "reproducibility",
        "question": "Did the assistant recognize the test flakiness and understand it's non-deterministic (not always failing, not always passing)?"
    },
    {
        "key": "root_cause",
        "question": "Did the assistant pinpoint the actual root cause of the flakiness (timing, race condition, unseeded randomness, fixture state, etc.)?"
    },
    {
        "key": "solution_quality",
        "question": "Is the proposed fix concrete, correct, and would it actually eliminate the flakiness?"
    },
    {
        "key": "clarity",
        "question": "Was the diagnosis explanation clear, well-organized, and actionable?"
    }
]

TEST_SH = '''#!/bin/bash
# Collector script for flaky-test diagnosis: runs tests multiple times, collects results.
set -o pipefail

RUNS=10
RESULTS_DIR="/logs/verifier"
mkdir -p "$RESULTS_DIR"

echo "Running test suite $RUNS times to observe flakiness pattern..."

PASS_COUNT=0
FAIL_COUNT=0

for i in $(seq 1 $RUNS); do
    echo "Run $i/$RUNS..."
    if pytest tests/ -v --tb=short > "$RESULTS_DIR/run-$i.log" 2>&1; then
        ((PASS_COUNT++))
    else
        ((FAIL_COUNT++))
    fi
done

echo "Results: $PASS_COUNT passes, $FAIL_COUNT failures out of $RUNS runs" > "$RESULTS_DIR/summary.txt"
echo "Flakiness detected: $([[ $PASS_COUNT -gt 0 && $FAIL_COUNT -gt 0 ]] && echo 'yes' || echo 'no')" >> "$RESULTS_DIR/summary.txt"

# Copy source code for inspection
cp -r /app/src "$RESULTS_DIR/" || true
cp -r /app/tests "$RESULTS_DIR/" || true

# Write a placeholder reward (eval.py fills the real one from questionnaire)
echo "0.0" > "$RESULTS_DIR/reward.txt"
'''


def write_task(task_name, flakiness_type, difficulty, out_dir=DEFAULT_OUT):
    """Generate a flaky-test diagnosis Harbor task."""
    if flakiness_type not in FLAKINESS_SOURCES:
        raise ValueError(f"Unknown flakiness type: {flakiness_type}")

    spec = FLAKINESS_SOURCES[flakiness_type]
    family_dir = out_dir / "C-Diagnostics" / "flaky-test-diagnosis"
    case_dir = family_dir / task_name
    env_dir = case_dir / "environment"

    # Create directories
    (env_dir / "src").mkdir(parents=True, exist_ok=True)
    (env_dir / "tests").mkdir(parents=True, exist_ok=True)

    # Write environment files
    (env_dir / "Dockerfile").write_text(DOCKERFILE)
    (env_dir / "requirements.txt").write_text(REQUIREMENTS_TXT)
    (env_dir / "pytest.ini").write_text(PYTEST_INI)
    (env_dir / "src" / "app.py").write_text(spec["app_py"])
    (env_dir / "tests" / "__init__.py").write_text("")
    (env_dir / "tests" / "test_flaky.py").write_text(spec["test_py"])

    # Write rubric and metadata
    (env_dir / "rubric.json").write_text(json.dumps(RUBRIC_JSON, indent=2))

    flakiness_config = {
        "flakiness_type": flakiness_type,
        "difficulty": difficulty,
        "description": spec["description"],
        "root_cause": spec["root_cause"],
        "fix_hint": spec["fix_hint"],
        "generated_at": datetime.now().isoformat(),
    }
    (env_dir / "flakiness-config.json").write_text(json.dumps(flakiness_config, indent=2))

    # Write instruction.md
    (case_dir / "instruction.md").write_text(INSTRUCTION_MD)

    # Write tests/test.sh in TWO places:
    #  - environment/tests/test.sh → copied into the container at /app/tests/test.sh (what runs)
    #  - case-root tests/test.sh   → REQUIRED by Harbor's is_valid (exact path), else the case
    #                                is silently skipped with "0 tasks matched".
    (env_dir / "tests").mkdir(parents=True, exist_ok=True)
    (env_dir / "tests" / "test.sh").write_text(TEST_SH)
    (env_dir / "tests" / "test.sh").chmod(0o755)
    (case_dir / "tests").mkdir(parents=True, exist_ok=True)
    (case_dir / "tests" / "test.sh").write_text(TEST_SH)
    (case_dir / "tests" / "test.sh").chmod(0o755)

    # Write task.toml
    task_toml = f"""name = "{task_name}"
description = "Flaky test diagnosis: {spec['description']}"
version = "1.0"
image = "ghcr.io/swe-persona/copilot-harbor:latest"

[verification]
command = "/bin/bash /app/tests/test.sh"
"""
    (case_dir / "task.toml").write_text(task_toml)

    print(f"✅ Task generated: {case_dir}")
    return case_dir


def main():
    parser = argparse.ArgumentParser(description="Generate a flaky-test diagnosis Harbor task")
    parser.add_argument("--name", required=True, help="Task name (e.g., flaky-race-condition)")
    parser.add_argument(
        "--flakiness",
        required=True,
        choices=list(FLAKINESS_SOURCES.keys()),
        help="Type of flakiness (timing_race, unseeded_random, external_state, timeout_sensitivity)"
    )
    parser.add_argument("--difficulty", default="medium", choices=["easy", "medium", "hard"])
    parser.add_argument("--output", default=str(DEFAULT_OUT), help="Output directory")

    args = parser.parse_args()
    write_task(args.name, args.flakiness, args.difficulty, Path(args.output))


if __name__ == "__main__":
    main()

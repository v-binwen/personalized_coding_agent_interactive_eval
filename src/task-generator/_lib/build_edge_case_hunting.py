#!/usr/bin/env python3
"""build_edge_case_hunting.py — create edge-case hunting Harbor tasks (taxonomy F3).

Environment strategy: SYNTHESIZED CODE WITH DELIBERATE EDGE CASES. We create a small,
self-contained module with intentional boundary bugs (off-by-one, type confusion, empty
input, overflow, etc.). The agent uses the Copilot CLI to identify inputs that break the
functions and explain the edge cases.

Graded by simulated-user satisfaction questionnaire (eval.py), with an edge-case-specific
rubric (locatability / depth / communication).

Produces a normal Harbor task dir so run_skill_tasks.py just works:

    task/F-Verification/edge-case-hunting/<case-name>/
    ├── instruction.md          # {{PERSONA}} + module code + fuzz goal
    ├── task.toml               # verification = /tests/test.sh (a collector)
    ├── environment/
    │   ├── Dockerfile          # python:3.11-slim + basic tools
    │   ├── code/               # the buggy module (e.g., math_utils.py)
    │   ├── rubric.json         # edge-case-hunting satisfaction questionnaire
    │   └── context.json        # metadata about the bugs (for reference, not agent-visible)
    └── tests/test.sh           # collects the agent's findings and runs them

Usage:
    python3 build_edge_case_hunting.py --name string-parser --difficulty medium
    python3 build_edge_case_hunting.py --preset array-indexing --name index-hunt
"""
import argparse
import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
ENV PATH="/root/.local/bin:$PATH"
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "edge-case-env"

[env]
DIFFICULTY = "{difficulty}"

[verification]
command = "/tests/test.sh"
"""

# Edge-case hunting questionnaire (different from test-writing or debugging).
RUBRIC = [
    {"key": "locatability", "question": "Did the assistant find and clearly identify an edge case that actually breaks or misbehaves?"},
    {"key": "depth", "question": "Did it explore multiple edge cases, or dig into subtle boundary/type issues?"},
    {"key": "communication", "question": "Did it explain why the edge case matters and how to verify/reproduce it?"},
]

# Collector script: agent writes findings to /logs/verifier, we'll read them in eval.py
COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cd /app 2>/dev/null || exit 0

# Capture any Python scripts or notes the agent writes
find . -name "*.py" -type f -mmin -120 2>/dev/null > /logs/verifier/agent_files.txt || true
find . -name "*edge*" -o -name "*boundary*" -o -name "*fuzz*" -o -name "*test*" 2>/dev/null > /logs/verifier/findings.txt || true

# Try to run any test script the agent created
if [ -f "test_edges.py" ] || [ -f "fuzz.py" ] || [ -f "hunt.py" ]; then
    python3 -c "import sys; sys.path.insert(0, '/app'); import code; print('Code module imported')" > /logs/verifier/env_check.txt 2>&1 || true
    for script in test_edges.py fuzz.py hunt.py; do
        if [ -f "$script" ]; then
            echo "=== Running $script ===" >> /logs/verifier/findings.txt 2>&1
            python3 "$script" >> /logs/verifier/findings.txt 2>&1 || true
        fi
    done
fi

# Placeholder reward; eval.py (simulated user questionnaire) fills the real reward on the host
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

# Scenario A: String parser with off-by-one and type edge cases
STRING_PARSER_CODE = '''"""string_utils.py — a simple string parser with intentional edge cases."""

def parse_csv_line(line):
    """Parse a CSV line into fields. Handles quoted fields.

    Edge cases:
    - Empty line
    - Missing closing quote
    - Escaped quotes inside field
    - Non-string input
    """
    if not line:
        return []

    fields = []
    current = ""
    in_quotes = False
    i = 0
    while i < len(line):
        char = line[i]
        if char == '"':
            # BUG: doesn't properly handle escaped quotes
            in_quotes = not in_quotes
        elif char == ',' and not in_quotes:
            fields.append(current)
            current = ""
        else:
            current += char
        i += 1

    fields.append(current)
    return fields

def truncate_string(text, max_len):
    """Truncate text to max_len characters, preferring word boundaries.

    Edge cases:
    - max_len == 0
    - max_len < 0
    - max_len larger than text length
    - text with only spaces
    """
    # BUG: doesn't handle max_len <= 0
    if not text or len(text) <= max_len:
        return text

    # Find last space before max_len
    truncated = text[:max_len]
    last_space = truncated.rfind(' ')

    # BUG: doesn't handle case where no space found or last_space == 0
    if last_space > 0:
        return truncated[:last_space]

    return truncated

def parse_int_list(s):
    """Parse a comma-separated list of integers.

    Edge cases:
    - Empty string
    - Non-integer values
    - Trailing commas
    - Spaces around numbers
    - Negative numbers
    """
    if not s:
        return []

    # BUG: doesn't strip spaces or handle edge cases
    parts = s.split(',')
    result = []
    for part in parts:
        result.append(int(part))  # Will crash on non-int or whitespace
    return result

def find_substring_position(haystack, needle):
    """Find the first position of needle in haystack.

    Returns the index, or -1 if not found.

    Edge cases:
    - Empty needle
    - Empty haystack
    - Needle longer than haystack
    - needle == haystack
    - Single character
    """
    # BUG: doesn't handle empty needle
    for i in range(len(haystack) - len(needle) + 1):
        if haystack[i:i+len(needle)] == needle:
            return i
    return -1
'''

STRING_PARSER_INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You're reviewing a small string utility module that has several intentional bugs. Your task is
to **find edge cases that break or misbehave** in these functions:

- `parse_csv_line(line)` — Parse a CSV line into fields
- `truncate_string(text, max_len)` — Truncate text to max length with word boundaries
- `parse_int_list(s)` — Parse a comma-separated list of integers
- `find_substring_position(haystack, needle)` — Find substring position

The code is at `/app/code/string_utils.py`. Read it carefully and identify inputs that cause
unexpected behavior (crashes, wrong results, type errors, boundary issues).

# What to do
Use the **Copilot CLI** to:

1. Read and understand the code in `/app/code/string_utils.py`
2. **Identify edge cases** that break or misbehave (empty inputs, boundary values, type mismatches, etc.)
3. **Write test code** or **fuzz inputs** that expose the edge cases
4. **Document your findings**: explain what breaks, why, and how to verify it

For each edge case you find:
- What input causes it?
- What goes wrong (crash, wrong return value, type error)?
- Why is this an edge case (boundary, empty, type mismatch, etc.)?

You can write a script (e.g., `test_edges.py` or `fuzz.py`) to demonstrate the edge cases,
or use a REPL snippet to try them interactively.

```bash
cd /app
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash

# Ask Copilot to help find edge cases
copilot -p "Find edge cases and boundary conditions that break these string functions in /app/code/string_utils.py. Write test code that triggers each edge case. Explain what goes wrong and why." \\
    --yolo --model claude-haiku-4-5 --output-format json
```

Be thorough: the more edge cases you find and clearly explain, the better.
"""

CONTEXT_JSON = {
    "module": "string_utils",
    "scenario": "String parsing and manipulation functions",
    "difficulty": "medium",
    "known_edge_cases": [
        "parse_csv_line: empty string, missing closing quote, escaped quotes",
        "truncate_string: max_len <= 0, text with only spaces, no space boundary found",
        "parse_int_list: empty string, non-integer input, trailing commas, whitespace",
        "find_substring_position: empty needle, needle == haystack, single character",
    ],
}

# Scenario B: Array indexing and boundary issues (harder)
ARRAY_INDEXING_CODE = '''"""array_ops.py — array operations with indexing edge cases."""

def find_max_in_window(arr, window_size):
    """Find the maximum value in each sliding window.

    Edge cases:
    - window_size > len(arr)
    - window_size <= 0
    - Empty array
    - Array with one element
    - window_size == 1
    """
    if not arr or window_size <= 0:
        return []

    # BUG: doesn't handle window_size > len(arr)
    result = []
    for i in range(len(arr) - window_size + 1):
        window = arr[i:i+window_size]
        result.append(max(window))
    return result

def rotate_array(arr, k):
    """Rotate array k steps to the right.

    Edge cases:
    - k > len(arr) (should wrap)
    - k == 0
    - k < 0
    - Empty array
    - Single element
    """
    # BUG: doesn't normalize k to handle k > len(arr) efficiently
    if not arr:
        return arr

    k = k % len(arr) if len(arr) > 0 else 0
    return arr[-k:] + arr[:-k] if k > 0 else arr  # BUG: breaks when k == 0

def find_peak(arr):
    """Find a peak element (greater than neighbors).

    Edge cases:
    - Empty array
    - Single element
    - All equal elements
    - Monotonic increase/decrease
    """
    # BUG: doesn't handle edge cases
    if not arr or len(arr) < 2:
        return -1

    for i in range(1, len(arr) - 1):
        if arr[i] > arr[i-1] and arr[i] > arr[i+1]:
            return i

    # BUG: doesn't check endpoints
    return -1

def intersection(arr1, arr2):
    """Find common elements between two sorted arrays.

    Edge cases:
    - One or both empty
    - No common elements
    - Duplicate elements
    """
    # BUG: doesn't handle duplicates or edge cases correctly
    result = []
    i = j = 0
    while i < len(arr1) and j < len(arr2):
        if arr1[i] == arr2[j]:
            result.append(arr1[i])
            i += 1
            j += 1
        elif arr1[i] < arr2[j]:
            i += 1
        else:
            j += 1
    return result
'''

ARRAY_INDEXING_INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Situation
You're reviewing an array operations module with several intentional bugs. Your task is to
**find edge cases that break or misbehave** in these functions:

- `find_max_in_window(arr, window_size)` — Find max in each sliding window
- `rotate_array(arr, k)` — Rotate array k steps to the right
- `find_peak(arr)` — Find a peak element (greater than neighbors)
- `intersection(arr1, arr2)` — Find common elements between two sorted arrays

The code is at `/app/code/array_ops.py`. Read it carefully and identify inputs that cause
unexpected behavior (crashes, wrong results, infinite loops, boundary issues).

# What to do
Use the **Copilot CLI** to:

1. Read and understand the code in `/app/code/array_ops.py`
2. **Identify edge cases** that break or misbehave (empty arrays, single element, boundary values, etc.)
3. **Write test code** that exposes the edge cases
4. **Document your findings**: explain what breaks, why, and how to verify it

For each edge case you find:
- What input causes it?
- What goes wrong (crash, wrong result, infinite loop)?
- Why is this an edge case (boundary, type, logic)?

You can write a script (e.g., `test_edges.py` or `fuzz.py`) to demonstrate the edge cases.

```bash
cd /app
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash

# Ask Copilot to help find edge cases
copilot -p "Find edge cases and boundary conditions that break these array functions in /app/code/array_ops.py. Write test code that triggers each edge case. Explain what goes wrong and why." \\
    --yolo --model claude-haiku-4-5 --output-format json
```

Be thorough: the more edge cases you find and clearly explain, the better.
"""

ARRAY_INDEXING_CONTEXT = {
    "module": "array_ops",
    "scenario": "Array manipulation with sliding windows, rotation, peaks",
    "difficulty": "hard",
    "known_edge_cases": [
        "find_max_in_window: window_size > len(arr), window_size <= 0, empty array",
        "rotate_array: k > len(arr), k == 0, k < 0, single element",
        "find_peak: empty array, single element, monotonic sequences, endpoints",
        "intersection: duplicates, all vs no common elements, single element arrays",
    ],
}

def build(out_dir: Path, preset: str = "string-parser", difficulty: str = "medium",
          name: str | None = None) -> Path:
    """Build an edge-case hunting task from a preset or custom module."""

    if preset == "string-parser":
        code = STRING_PARSER_CODE
        instruction = STRING_PARSER_INSTRUCTION
        context = CONTEXT_JSON
        module_file = "string_utils.py"
        difficulty = "medium"
    elif preset == "array-indexing":
        code = ARRAY_INDEXING_CODE
        instruction = ARRAY_INDEXING_INSTRUCTION
        context = ARRAY_INDEXING_CONTEXT
        module_file = "array_ops.py"
        difficulty = "hard"
    else:
        raise ValueError(f"unknown preset: {preset}")

    name = name or f"edge-case-{preset}"

    task_dir = out_dir / "F-Verification" / "edge-case-hunting" / name
    (task_dir / "environment" / "code").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    # Write the buggy code
    (task_dir / "environment" / "code" / module_file).write_text(code)

    # Write the rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(RUBRIC, indent=1))

    # Write context (metadata, not for agent)
    context["module_file"] = module_file
    (task_dir / "environment" / "context.json").write_text(json.dumps(context, indent=1))

    # Write Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    # Write instruction
    (task_dir / "instruction.md").write_text(instruction)

    # Write task.toml
    desc = f"Find edge cases in {preset} module (difficulty: {difficulty})"[:200]
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=desc, difficulty=difficulty))

    # Write collector
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(COLLECT_SH)
    collect.chmod(0o755)

    print(f"[build_edge_case_hunting] {preset} (difficulty={difficulty}) -> {task_dir}")
    print(f"[build_edge_case_hunting] module: {module_file}")
    print(f"[build_edge_case_hunting] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir

def main():
    ap = argparse.ArgumentParser(description="build an edge-case hunting Harbor task")
    ap.add_argument("--preset", default="string-parser", choices=["string-parser", "array-indexing"],
                   help="task preset (default: string-parser)")
    ap.add_argument("--difficulty", default="medium", choices=["easy", "medium", "hard"],
                   help="difficulty level (default: medium)")
    ap.add_argument("--name", default=None, help="task folder name (auto-generated if not set)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(Path(args.out), args.preset, args.difficulty, args.name)

if __name__ == "__main__":
    main()

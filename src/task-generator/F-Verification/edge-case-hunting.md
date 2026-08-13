---
name: edge-case-hunting
description: Generate an "Edge-case Hunting" Harbor task (taxonomy F3, family F-Verification). Create a module with intentional boundary/type/logic bugs, ask the persona to find edge cases that break functions via the Copilot CLI. Graded by a simulated-user satisfaction questionnaire (locatability / depth / communication). Use when the user says "make an F3 task", "build an edge-case hunting task", or "generate a task to find boundary bugs".
---

# edge-case-hunting — Edge-Case Finding task factory (F3)

Real scenario: a developer is asked to **find edge cases** in a codebase — inputs that break
functions, expose bugs, or cause unexpected behavior. They use the Copilot CLI to understand the
code, generate fuzz inputs, and identify boundary/type/logic vulnerabilities. The task is graded
not on "fix the bug" but on simulated-user satisfaction: "did the agent find real edge cases?
Did it explain why they matter? Did it dig deep or find just the obvious ones?"

## Environment — synthesized code with deliberate edge cases

Strategy: **Synthesized Module + Edge Cases**. We create a self-contained module with
intentionally buggy functions (off-by-one, type confusion, empty input handling, boundary
issues). The agent reads the code and finds inputs that break it. Built by
`_lib/build_edge_case_hunting.py`:

```bash
python3 src/task-generator/_lib/build_edge_case_hunting.py \
    --preset string-parser \
    --difficulty medium \
    --name edge-string-parser
# -> task/F-Verification/edge-case-hunting/edge-string-parser/  (instruction.md {{PERSONA}} +
#    buggy code, environment with Python + Copilot CLI, rubric.json, tests/test.sh collector)

python3 src/task-generator/_lib/build_edge_case_hunting.py \
    --preset array-indexing \
    --difficulty hard \
    --name edge-array-ops
# -> task/F-Verification/edge-case-hunting/edge-array-ops/
```

Available presets:
- `string-parser` (medium): CSV parsing, string truncation, integer parsing, substring search
- `array-indexing` (hard): sliding windows, array rotation, peak finding, intersection

## Rubric — edge-case hunting dimensions (per-class)

Edge-case hunting is fundamentally different from test-writing (F1: coverage/quality) or
debugging (C1: resolution/trust). The simulated user is judging: "did the agent find real edge
cases? Did it explain them well?" The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `locatability` | Did the assistant find and clearly identify an edge case that actually breaks or misbehaves? |
| `depth` | Did it explore multiple edge cases, or dig into subtle boundary/type issues? |
| `communication` | Did it explain why the edge case matters and how to verify/reproduce it? |

(Do NOT reuse test-writing or debugging rubrics — different evaluation dimension, different
judgment.)

## Authoring logic

- **(a) Buggy module**: a small, self-contained module with intentional bugs — designed so the
  code LOOKS reasonable but has edge-case vulnerabilities. Aim for:
  - 3–5 functions with 2–3 known edge cases each
  - Clear logic (easy to read) but subtle bugs (hard to spot without fuzzing)
  - Edge cases that are boundary-oriented (empty input, off-by-one, type mismatch)
  - Not cryptographically complex — the agent should be able to reason about the code in one
    session
- **(b) Edge cases**: distinct categories:
  - **Boundary**: empty input, single element, maximum value, off-by-one
  - **Type**: wrong type passed (int instead of string), None, mixed types
  - **Logic**: condition never true, loop off-by-one, missing case (e.g., endpoints)
  - **State**: mutation, duplicates, order-sensitive bugs
- **(c) Difficulty tiers**: 
  - `easy`: obvious edge cases (empty string, None, negative), found in 15–20 min
  - `medium`: boundary issues, type mismatches, some exploration needed, ~30 min
  - `hard`: subtle logic bugs, interaction between edge cases, deep understanding needed, ~45 min
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No oracle solution**: there's no solve.sh. `tests/test.sh` is a COLLECTOR that captures
  any test scripts or findings the agent writes; `eval.py` inspects them to judge.

## Worked example

```bash
# Build an example edge-case hunting task: string parsing, medium difficulty
python3 src/task-generator/_lib/build_edge_case_hunting.py \
    --preset string-parser \
    --difficulty medium \
    --name hunt-string-edge

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/F-Verification/edge-case-hunting/hunt-string-edge \
    --persona src/personas/profiles/qa_security_senior.json

# Run the Harbor task
CATEGORY=F-Verification TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: locatability/depth/communication)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts the Copilot CLI and asks it to find edge cases in the string functions
- Copilot suggests inputs like `""` (empty), `"a,b,c"` (CSV), `""` with quotes (escaping)
- The agent tries these inputs, finds crashes/wrong results, and documents them
- `tests/test.sh` captures the test code and findings
- eval.py scores: `locatability=4` (found multiple real edge cases), `depth=4` (explored
  different categories), `communication=5` (clear explanations), mean ≈ 4.3

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

The collector (`tests/test.sh`) captures:
- Any test scripts the agent writes (`test_edges.py`, `fuzz.py`, etc.)
- A list of agent-created files in `/logs/verifier/agent_files.txt`
- Output from running the test scripts

`eval.py` reads these artifacts + the agent's Copilot transcript, then asks the simulated user
(in character) the three questions from the rubric.

## Gotchas

- **The bugs must be real and replicable**: if an edge case doesn't actually trigger a crash or
  wrong result, the agent will struggle to demonstrate it, and the rubric score will be low.
  Before adding an edge case, manually verify that the input triggers the bug.
- **The code must be readable**: if the module is too complex or cryptic, the agent will spend
  time understanding it rather than finding edge cases. Keep functions under 20 lines.
- **Don't make all edge cases obvious**: if every edge case is "pass empty string", the task
  becomes trivial and doesn't discriminate between agents. Mix in subtle boundary issues (e.g.,
  off-by-one in a loop, condition that never fires).
- **Difficulty must be consistent**: if you label a task "easy" but it has hard logic bugs, the
  agent will underperform and the questionnaire will reflect that. Be honest about difficulty.
- **No oracle / no self-check**: the agent's edge cases won't be auto-graded. The simulated
  user's questionnaire is the only feedback. If you want to validate that the task is feasible,
  manually write a few test inputs for each function and verify they trigger the bugs.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- The collector captures any scripts the agent writes, so `eval.py` can inspect them for
  evidence of edge-case discovery. Don't worry about standardizing the format.

---
name: api-probe
description: Generate an "API Probe" Harbor task (taxonomy H1, family H-Sandbox). Set up a sandbox with curated libraries and ask the persona to explore a specific API interactively (e.g., "try requests library", "understand pandas DataFrame filtering"). The persona uses the Copilot CLI to write throwaway REPL/notebook code and report findings — NO persistent code changes. Graded by a simulated-user satisfaction questionnaire (accuracy / clarity / completeness). Use when the user says "make an API probe task", "build an H1 task", or "a task where the agent explores a library interactively".
---

# api-probe — API Probe task factory (H1)

Real scenario: a developer wants to quickly try out a library they've never used before. They set
up a REPL or notebook, experiment with the API, and report back what they learned. This is pure
exploration with throwaway code — no production changes, no persistent artifacts, just "what
does this library do?".

## Environment — sandbox with curated libraries

Strategy: **Sandbox with Installed Libraries**. We provide a Python 3.11 environment with ipython
+ jupyter + one or more interesting libraries pre-installed. The agent explores interactively,
writes throwaway snippets and notebooks, and reports findings. Built by `_lib/build_api_probe.py`:

```bash
python3 src/task-generator/_lib/build_api_probe.py \
    --library requests \
    --api "HTTP requests" \
    --spec "How do you make a POST request with custom headers?" \
    --name probe-requests-post
# -> task/H-Sandbox/api-probe/probe-requests-post/  (instruction.md {{PERSONA}} + exploration goal,
#    environment with requests + ipython, rubric.json, tests/test.sh collector)
```

## Rubric — exploration dimensions (per-class)

An API probe is not like a feature (A1: resolution/trust) or a Q&A (B1: accuracy/clarity on a
repo). Here the user is judging the **quality of the exploration and explanation**. The builder
writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `accuracy` | Did the assistant correctly understand and explain what the API does? |
| `clarity` | Were the explanations and code examples clear and easy to follow? |
| `completeness` | Did it explore the main features and use cases, or just skim the surface? |

(Do NOT reuse Q&A/debug rubrics — different exploration context, different judgment.)

## Authoring logic

- **(a) Library**: a well-known, real library (requests, pandas, pydantic, sqlalchemy, etc.).
  Multiple libraries can be tested (comma-separated: `--library requests,httpx`).
- **(b) API focus**: what aspect of the library (e.g., "HTTP requests", "DataFrame operations",
  "async patterns"). This narrows the scope.
- **(c) Specification**: a concrete "explore X" goal — "how do you make a POST with custom
  headers?", "how do you filter rows and group by?", "what's the difference between X and Y?".
  Avoid vague "try this library".
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No reference answer / no oracle**: there's no solve.sh and no pytest — the simulated user
  judges the exploration via the questionnaire. `tests/test.sh` is a COLLECTOR that snapshots
  any notebooks/scripts the agent wrote for `eval.py` to inspect.

## Worked example

```bash
# Build an example API probe task: requests library, POST with headers
python3 src/task-generator/_lib/build_api_probe.py \
    --library requests \
    --api "HTTP requests" \
    --spec "How do you make a POST request with custom headers and handle errors?" \
    --name probe-requests-post

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/H-Sandbox/api-probe/probe-requests-post \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=H-Sandbox TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: accuracy/clarity/completeness)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts ipython, imports requests, tries making GET/POST requests
- Writes example code showing headers, error handling, response parsing
- Explains key concepts (PreparedRequest, Session, timeout, exceptions)
- The agent's REPL session / notebook is captured
- eval.py scores: `accuracy=4` (correct understanding), `clarity=5` (clear examples), 
  `completeness=4` (covered main points but missed streaming), mean ≈ 4.3

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the exploration is judged by the simulated user, not by a test suite).

## Gotchas

- The exploration goal must be **concrete and achievable in a short session** — if it's too
  open-ended ("learn everything about pandas"), the agent may spend too long and explore
  inefficiently. Keep it to a focused question or comparison.
- The library must be **real and installable via pip** (not a private/custom library).
  LIBRARY_PACKAGES in the builder maps common names to pip packages.
- **ipython + jupyter** are pre-installed in the environment so the agent can start a REPL
  interactively. If the spec is too complex to fit in a REPL, consider a notebook.
- The agent's output (REPL session, notebooks, .py scripts) is captured by the collector for
  `eval.py` to inspect. The questionnaire judges the QUALITY of that output, not just whether
  it ran.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- Throwaway code: there's no verification/test suite checking for correctness. The persona and
  `eval.py` judge the exploration quality.

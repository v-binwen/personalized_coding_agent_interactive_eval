---
name: greenfield-scaffold
description: Generate a "Greenfield Scaffold" Harbor task (taxonomy A4, family A-Development). Start with an empty directory and ask the persona to build a new project from scratch (e.g., "build a FastAPI server", "create a React component library"). The persona drives the Copilot CLI to scaffold the project — NO modifying existing code. Graded by a simulated-user satisfaction questionnaire (usability / fit / structure). Use when the user says "make a greenfield scaffold task", "build an A4 task", or "a task where the agent creates a new project from scratch".
---

# greenfield-scaffold — Greenfield Scaffold task factory (A4)

Real scenario: a developer has an idea for a new project and wants to quickly bootstrap it from
scratch. They describe what they want to the CLI agent, which BUILDS it from an empty directory.
This is different from A1–A3 (modifying existing code) — here the canvas is blank.

## Environment — empty directory + language runtime

Strategy: **Greenfield (empty)**. We provide a minimal, empty `/app` directory and a language-
specific runtime (Python 3.11, Node 20, etc.). The agent is responsible for building the entire
project structure from nothing. Built by `_lib/build_greenfield.py`:

```bash
python3 src/task-generator/_lib/build_greenfield.py \
    --language python \
    --spec "Build a FastAPI REST API server with models for users and posts" \
    --name fastapi-api
# -> task/A-Development/greenfield-scaffold/fastapi-api/  (instruction.md {{PERSONA}} + spec,
#    empty /app, rubric.json, tests/test.sh collector)
```

## Rubric — greenfield dimensions (per-class)

Greenfield scaffolding is not like A1 (feature: resolution/trust/communication) or A2 (refactor:
behavior_kept/readability/trust). Here the user is judging the *generated project*, not a fix or
feature. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `usability` | Does the generated project run/work as-is without errors? |
| `fit` | Does the project match what you asked for (language, structure, features)? |
| `structure` | Is the code organized sensibly (conventions, modularity, clarity)? |

(Do NOT reuse feature/refactor rubrics — different class, different judgment.)

## Authoring logic

- **(a) Language**: target language (python, javascript, typescript, go, rust). The builder
  provides a language-specific runtime.
- **(b) Specification**: a concrete "build X" goal — "a FastAPI server", "a React component
  library", "a CLI tool for processing CSVs". Avoid vague "make something good".
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(d) No reference answer / no oracle**: there's no solve.sh and no pytest — the simulated
  user judges the scaffolded project via the questionnaire. `tests/test.sh` is a COLLECTOR that
  snapshots the project structure for `eval.py` to inspect.

## Worked example

```bash
# Build an example greenfield task: Python FastAPI project
python3 src/task-generator/_lib/build_greenfield.py \
    --language python \
    --spec "Build a FastAPI REST API with GET/POST endpoints for a simple task manager" \
    --name fastapi-taskmanager

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/A-Development/greenfield-scaffold/fastapi-taskmanager \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=A-Development TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: usability/fit/structure)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona runs Copilot CLI to scaffold a FastAPI project
- Copilot generates project structure, main.py, requirements.txt, etc.
- The persona reviews the generated code and judges it
- eval.py scores: `usability=4` (project runs but has a minor issue), `fit=5` (exact spec), 
  `structure=4` (well-organized), mean ≈ 4.3

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the scaffolded project is judged by the simulated user, not by a test suite).

## Gotchas

- The specification must be **concrete and achievable in a single turn** — if it's too large
  ("build a full production system"), the agent can't finish and the task times out. Keep specs
  to "small new project" scope.
- The language runtime must be able to **install packages** (via pip/npm/cargo/etc.) if the
  spec requires dependencies. The builder's Dockerfile should have the package manager available.
- **Verify the generated project works**: check that generated code imports/runs cleanly. If
  every output times out trying to verify, the spec may be too ambitious.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- The generated project lives at `/app`; the collector snapshots it. `eval.py` inspects the
  structure and the agent's reasoning about whether it's usable/fits/is well-structured.

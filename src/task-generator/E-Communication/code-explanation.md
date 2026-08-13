---
name: code-explanation
description: Generate a "Code explanation for humans" Harbor task (taxonomy E4, family E-Communication). Pull a REAL repo read-only and ask the persona to explain a tricky module to a newcomer. The persona drives the Copilot CLI to produce a clear walkthrough suitable for someone joining the team — NO code changes. Graded by a simulated-user satisfaction questionnaire (clarity / completeness / accessibility / usefulness). Use when the user says "make a code explanation task", "build an E4 task", or "a task where the agent teaches a newcomer about a module".
---

# code-explanation — Code explanation task factory (E4)

Real scenario: a new team member joins and needs to learn a tricky module. Rather than reading
docs (often stale or sparse), they ask a CLI agent to explain it in human-friendly terms —
covering purpose, main components, interactions, and key patterns. This teaches the agent to
communicate technical concepts clearly and concretely, a critical skill in code review and
onboarding.

## Environment — real repo, read-only

Strategy: **Real repo (read-only)**. We snapshot a real GitHub repo at `/app/repo`; the agent
only reads/searches it to produce an explanation, so **nothing is installed and nothing runs** —
the environment is "ready" the moment the snapshot is in place. Built by
`_lib/build_code_explanation.py`:

```bash
python3 src/task-generator/_lib/build_code_explanation.py <owner/repo> \
    --module "auth.py" [--context "security intern"] [--ref main]
# -> task/E-Communication/code-explanation/explain-<slug>/  (instruction.md {{PERSONA}} + module,
#    repo snapshot, rubric.json, tests/test.sh collector)
```

## Rubric — explanation dimensions (per-class)

A code-explanation task is judged on whether the EXPLANATION was clear and useful, not whether
code was written. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `clarity` | Is the explanation clear and easy for a newcomer to follow? |
| `completeness` | Does it explain the key concepts, main functions, and how they interact? |
| `accessibility` | Does it avoid jargon or explain unfamiliar terms well? |
| `usefulness` | Would you, as a newcomer, feel ready to work with this module after reading it? |

(NOT debug's `resolution`/`trust`, NOT Q&A's `accuracy` — explanations care about pedagogy and
clarity of communication.)

## Authoring logic

- **(a) Repo**: a real, reasonably-known repo with substantial modules worth explaining.
- **(b) Module**: pick a tricky or non-obvious module — one that would benefit from a clear
  walkthrough (authentication, serialization, middleware, data structures, etc.). Avoid trivial
  modules or single-function files.
- **(c) Context**: set the newcomer's background (e.g., "junior dev", "security intern",
  "first time with this language") to shape what the agent should explain. Kept in `context.txt`.
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No oracle**: there's no solve.sh and no pytest — the simulated user judges the
  explanation via the questionnaire.

## Worked example

```bash
python3 src/task-generator/_lib/build_code_explanation.py psf/requests \
    --module "adapters.py" \
    --context "developer new to requests internals" \
    --ref main --name requests-explain-adapters
python3 src/task-generator/_lib/inject_persona.py \
    --task task/E-Communication/code-explanation/requests-explain-adapters \
    --persona src/personas/profiles/dev_junior.json
CATEGORY=code-explanation TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>     # questionnaire scores
```

## Delivery

Point the user at the bridge runner `src/scripts/run_skill_tasks.py`, then grade
with `_lib/eval.py`. No oracle self-check (no ground-truth answer).

## Gotchas

- The module must be substantial enough to explain — avoid single-function files or trivial
  utilities.
- Read-only: don't add dependency-install steps; the agent isn't running the code.
- Keep the `{{PERSONA}}` placeholder.
- Module path should be relative to repo root (e.g., `auth.py` or `src/core/database.py`).
- The context (newcomer background) shapes what depth and examples the agent should provide —
  make it concrete so the agent can tailor the explanation.

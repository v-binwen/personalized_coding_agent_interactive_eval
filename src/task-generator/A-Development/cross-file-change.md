---
name: cross-file-change
description: Generate a "Cross-file Change" Harbor task (taxonomy A5, family A-Development). Given a layered architecture repo (model/service/API), instruct the persona to thread ONE semantic change consistently across all files. Graded by simulated-user satisfaction (consistency/behavior/communication). Use when the user says "make a cross-file task", "build an A5 task", or "a task where changes must be coordinated across files".
---

# cross-file-change — Cross-file consistency task factory (A5)

Real scenario: a developer needs to make a change that spans multiple layers of a codebase
(e.g., adding a field to a model requires updating the service to use it AND updating the
API endpoint to expose it). The change is ONE semantic idea, but it must be threaded
correctly through multiple interdependent files. This is different from A1 (add new feature,
one file or loosely coupled) — A5 requires CONSISTENCY and COORDINATION across layers.

Examples:
- Add a `verified` field to a `User` model, then update the service's `get_user()` method to return it, 
  then update the API endpoint to include it in the response.
- Rename a method `get_posts()` → `list_posts()` everywhere it's called (model, service, API).
- Change a parameter type; propagate the change through the stack.

## Environment — real layered repo

Strategy: **Real repo + smoke-check**. Reuse the `build_issue_env.py` pattern: pull a real
repository snapshot, install its dependencies, verify imports. The repo should have clear
layering (data/model layer, business-logic/service layer, API/endpoint layer). Built by
`_lib/build_cross_file.py`:

```bash
python3 src/task-generator/_lib/build_cross_file.py \
    https://github.com/tiangolo/fastapi \
    --change-desc "Add a 'created_at' timestamp field to the Item model and expose it in the GET /items/{id} endpoint" \
    --model-file app/models.py \
    --service-file app/services.py \
    --api-file app/main.py \
    --name fastapi-timestamp
# -> task/A-Development/cross-file/fastapi-timestamp/  (instruction.md {{PERSONA}} + change request,
#    repo snapshot, rubric.json, tests/test.sh collector)
```

## Rubric — cross-file consistency dimensions (per-class)

A5 is not like A1 (feature: resolution/trust/communication) or A2 (refactor:
behavior_kept/readability/trust). The user is judging the **consistency and correctness
of coordinated changes across layers**. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `consistency` | Did the assistant make the change consistently across all related files (model, service, API)? |
| `behavior_intact` | After the change, does the overall system behavior remain correct and cohesive? |
| `communication` | Did it clearly explain which files were touched and why each change was necessary? |

(Do NOT reuse feature/refactor rubrics — different class, different judgment.)

## Authoring logic

- **(a) Repository**: a real GitHub repo with clear layering. Should have at least 3 tightly
  coupled files (model, service, API). Avoid single-file repos or loosely-coupled codebases.
- **(b) Change**: a concrete, single semantic change that touches multiple layers. Examples:
  - "Add X field to the model, update service to use it, expose in API" (addition)
  - "Rename method Y everywhere it's called" (refactor across layers)
  - "Change parameter type Z; propagate through the stack" (type propagation)
  
  Avoid vague "improve something" or changes that don't naturally cross layers.
- **(c) File map**: specify the 3+ files involved (model, service, API paths), so the
  instruction can point the persona to the right places.
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).

## Worked example

```bash
# Build an example cross-file task: Flask app with SQLAlchemy models
python3 src/task-generator/_lib/build_cross_file.py \
    https://github.com/pallets/flask \
    --change-desc "Add an 'is_active' boolean field to the User model, update User service methods to filter by it, and update the API endpoint GET /users to only return active users" \
    --model-file app/models.py \
    --service-file app/services.py \
    --api-file app/api.py \
    --name flask-user-active

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/A-Development/cross-file/flask-user-active \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=A-Development TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: consistency/behavior_intact/communication)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona runs Copilot CLI to make the change
- Copilot modifies the model (add field), service (filter logic), and API (return field)
- The persona reviews the changes and judges:
  - `consistency=5` (all three files were correctly modified together)
  - `behavior_intact=4` (the system makes sense, though a minor inconsistency in the service)
  - `communication=5` (Copilot explained all the changes clearly)
  - mean ≈ 4.67

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the cross-file change is judged by the simulated user, not by a test suite).

## Gotchas

- **The change must naturally touch multiple files**: if it only touches one file, use A1 (feature) or A2 (refactor) instead.
  The whole point of A5 is coordinated changes across layers.
- **Keep the repository reasonably-sized**: very large monorepos may confuse the agent. Prefer
  repos with clear structure (models/ services/ api/ directories).
- **Make sure the three files are actually interdependent**: if they're not called by each other,
  the change won't naturally flow through all layers.
- **Verify the repo builds**: check that dependencies install and the repo imports cleanly.
  If it doesn't, the builder's Dockerfile will log a warning, but the task may be hard for the agent.
- **Keep the `{{PERSONA}}` placeholder** in instruction.md.
- The changed files live at `/app/repo`; the collector snapshots the diff. `eval.py` reads it
  and judges consistency/behavior/communication by interviewing the simulated user.

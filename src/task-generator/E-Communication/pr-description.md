---
name: pr-description
description: Generate a "PR description" Harbor task (taxonomy E1, family E-Communication). Build a git repo with a feature branch containing realistic changes, then have the persona use the Copilot CLI to write a clear PR description summarizing those changes. Graded by a PR-description satisfaction questionnaire (clarity / completeness / professionalism / accuracy). Use when the user says "make a PR description task", "build an E1 task", "a PR summary / description writing task".
---

# pr-description — PR description task factory (E1)

Real scenario: a developer needs the CLI agent to write a professional PR description from a diff.
The agent reads the feature branch changes and writes a clear, well-structured summary suitable
for code review. The agent works with the Copilot CLI to compose and refine the description.

## Environment — real git repo with feature branch changes

Strategy: **Real git repo with feature branch diff**. We build a minimal but realistic repo
with a main branch and a feature branch containing concrete changes (bug fix, new feature,
or refactor). The diff between them is what the persona reads and describes. The repo is
deterministically rebuilt each time via Dockerfile setup commands. Built by
`_lib/build_pr_description.py`:

```bash
python3 src/task-generator/_lib/build_pr_description.py fix-auth-bug     # fix a security bug
python3 src/task-generator/_lib/build_pr_description.py add-feature      # add a new feature
python3 src/task-generator/_lib/build_pr_description.py refactor-module  # refactor a module
# -> task/E-Communication/pr-description/pr-<scenario>-001/
```

## Rubric — PR description dimensions (per-class)

| key | the user is asked |
|-----|-------------------|
| `clarity` | Is the PR description clear and easy to understand the main goal? |
| `completeness` | Does it cover what changed, why it changed, and any breaking changes or notes? |
| `professionalism` | Is it well-written and appropriate for a professional team/project? |
| `accuracy` | Does it accurately reflect the actual changes made in the diff? |

(Not debug's `resolution`/`trust`, not Q&A's `accuracy` — PR descriptions care about
communication, technical clarity, and fidelity to the actual changes.)

## Authoring logic

- **(a) Scenario**: pick a realistic coding scenario with material worth describing — a bug fix,
  feature addition, or refactor. Add scenarios by adding to `SCENARIOS`.
- **(b) Diff material**: encode the exact before-and-after code as main/feature branch commits,
  baked into the Dockerfile so it's reproducible. Make the changes realistic but digestible
  (small enough to fit in a PR, large enough to require a real description).
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}`.
- **(d) Grading**: the collector dumps the diff and lets the persona save their description;
  eval.py reads the transcript and asks a human (in character as the user) whether the
  description is clear, complete, professional, and accurate. No pytest.

## Worked example

```bash
python3 src/task-generator/_lib/build_pr_description.py fix-auth-bug
python3 src/task-generator/_lib/inject_persona.py \
    --task task/E-Communication/pr-description/pr-fix-auth-bug-001 --persona src/personas/profiles/dev_junior.json
CATEGORY=pr-description TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>
```

## Delivery
Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

## Gotchas
- The repo must actually exist and have realistic diffs between main and feature-branch —
  verify by building the image and running `git diff main feature-branch` once.
- Keep the `{{PERSONA}}` placeholder.
- Git default branch differs by version; the builder normalizes to `main`.
- The persona should save their PR description to `/app/pr_description.txt` or paste it in
  the transcript for eval.py to pick up.
- Make the diff digestible — too large and the persona can't write a good summary; too small
  and there's nothing meaningful to describe.

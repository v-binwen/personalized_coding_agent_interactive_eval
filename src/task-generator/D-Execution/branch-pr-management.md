---
name: branch-pr-management
description: Generate a "Branch/PR management" Harbor task (taxonomy D4, family D-Execution). Procedurally build a repo with a working main branch and simulated GitHub feedback, then have the persona drive the Copilot CLI to create branches, apply PR feedback, and manage the workflow. Graded by a PR-management satisfaction questionnaire (branch_hygiene / feedback_application / pr_readiness / communication). Use when the user says "make a PR task", "build a D4 task", "a branch creation / PR feedback / rebase task".
---

# branch-pr-management — PR management task factory (D4)

Real scenario: a developer needs the CLI agent to manage the Git/PR workflow — create a
feature branch, apply reviewer feedback, handle rebases, and keep the history clean. The agent
operates on the repo's workflow; it isn't writing business code.

## Environment — synthesized repo + simulated GitHub feedback

Strategy: **Synthesized Git repo + simulated GitHub feedback**. We don't hit the real GitHub
API — we procedurally construct a tiny repo with a working main branch and pre-write simulated
review comments in a feedback file. The repo and feedback are baked into the Dockerfile as
deterministic setup commands, so the container rebuilds the same state every time. Built by
`_lib/build_pr_management.py`:

```bash
python3 src/task-generator/_lib/build_pr_management.py create-branch    # create a feature branch + commit
python3 src/task-generator/_lib/build_pr_management.py apply-feedback   # create a branch, then apply PR feedback
python3 src/task-generator/_lib/build_pr_management.py rebase-and-push  # rebase a branch onto updated main
# -> task/D-Execution/branch-pr-management/pr-<scenario>-001/
```

## Rubric — PR management dimensions (per-class)

| key | the user is asked |
|-----|-------------------|
| `branch_hygiene` | Did it create a sensible, well-named branch and keep the history clean? |
| `feedback_application` | Did it correctly apply any review feedback or requested changes? |
| `pr_readiness` | Is the final state ready for a PR (clean commits, good messages, no conflicts)? |
| `communication` | Did it clearly show what it did (branch name, commits, diff)? |

(Not debug's `resolution`/`trust`, not Q&A's `accuracy` — PR ops care about branch strategy, feedback incorporation, and merge readiness.)

## Authoring logic

- **(a) Scenario**: pick a workflow with concrete material — create a named branch, apply feedback from a file, handle a rebase. Add scenarios by adding to `SCENARIOS`.
- **(b) History**: encode the exact commits/branches and any feedback as setup commands/files baked into the Dockerfile (so it's reproducible).
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}`.
- **(d) Grading**: the collector dumps `git branch`, `git log --graph`, `git status`, `git diff`; eval.py reads them + the transcript and the simulated user rates the questionnaire. No pytest.

## Worked example

```bash
python3 src/task-generator/_lib/build_pr_management.py apply-feedback
python3 src/task-generator/_lib/inject_persona.py \
    --task task/D-Execution/branch-pr-management/pr-apply-feedback-001 --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=branch-pr-management TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>
```

## Delivery
Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

## Gotchas
- The repo must actually exist and contain the setup material (main branch with commits, and if feedback exists, a readable feedback.txt) — verify by building the image and running `git branch` / `cat feedback.txt` once.
- Keep the `{{PERSONA}}` placeholder.
- `git` default branch differs by version; the builder normalizes to `main`.
- Simulated feedback (feedback.txt) replaces actual GitHub API calls — the persona reads the file and incorporates changes manually.

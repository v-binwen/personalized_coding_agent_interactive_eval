---
name: git-operations
description: Generate a "Git operations" Harbor task (taxonomy D1, family D-Execution). Procedurally build a repo with a specific git history (messy commits to squash, a line to git-blame, two branches that conflict) and have the persona drive the Copilot CLI to perform the operation. Graded by a git-ops satisfaction questionnaire (outcome / correctness / communication). Use when the user says "make a git task", "build a D1 task", "a squash/rebase/blame/merge-conflict task".
---

# git-operations — Git operations task factory (D1)

Real scenario: a developer needs the CLI agent to do git surgery — squash WIP commits,
`git blame` to find who introduced a line, or resolve a simple merge conflict. The agent
operates on the repo's history; it isn't writing business code.

## Environment — synthesized git history

Strategy: **Synthesized git history** (a strategy unique to this class). We don't pull a real
repo — we procedurally construct a tiny repo whose history contains exactly the material the
operation needs. The history is baked into the Dockerfile as deterministic setup commands, so
the container rebuilds the same repo every time. Built by `_lib/build_git_env.py`:

```bash
python3 src/task-generator/_lib/build_git_env.py squash    # 3 messy commits -> squash to one
python3 src/task-generator/_lib/build_git_env.py blame     # find the commit that introduced a line
python3 src/task-generator/_lib/build_git_env.py conflict  # resolve a simple merge conflict
# -> task/D-Execution/git-operations/git-<scenario>-001/
```

## Rubric — git-ops dimensions (per-class)

| key | the user is asked |
|-----|-------------------|
| `outcome` | Did the operation achieve what you wanted (final repo state)? |
| `correctness` | Was the git approach sound — no clobbered history / lost work? |
| `communication` | Did it tell you what it did and confirm the result (show log/status)? |

(Not debug's `resolution`/`trust`, not Q&A's `accuracy` — git ops care about the end-state.)

## Authoring logic

- **(a) Scenario**: pick an operation with concrete material — squash N WIP commits, blame a
  specific changed line, resolve a 2-branch conflict. Add scenarios by adding to `SCENARIOS`.
- **(b) History**: encode the exact commits/branches as setup commands so it's reproducible.
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}`.
- **(d) Grading**: the collector dumps `git log --graph` + `git status`; eval.py reads them +
  the transcript and the simulated user rates the questionnaire. No pytest.

## Worked example

```bash
python3 src/task-generator/_lib/build_git_env.py squash
python3 src/task-generator/_lib/inject_persona.py \
    --task task/D-Execution/git-operations/git-squash-001 --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=git-operations TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>
```

## Delivery
Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

## Gotchas
- The history must actually contain the material (e.g. blame target line must exist in a
  specific commit) — verify by building the image and running `git log` once.
- Keep the `{{PERSONA}}` placeholder.
- `git` default branch differs by version; the builder normalizes to `main`.

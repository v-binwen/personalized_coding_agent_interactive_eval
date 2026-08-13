---
name: code-review
description: Generate a "Code Review / Audit" Harbor task (taxonomy F2, family F-Verification). Pull a real GitHub PR/commit, apply the diff to a repo snapshot, ask the persona to audit the change via the Copilot CLI for correctness, security, and quality issues. Graded by simulated-user satisfaction questionnaire (correctness / security / communication). Use when the user says "make an F2 task", "build a code-review task", "generate a code-audit task", or "review a PR".
---

# code-review — Code Review / Audit task factory (F2)

Real scenario: a developer is asked to review a code change (a PR or commit) in an open-source
or internal project. They use the Copilot CLI to audit the change for correctness bugs,
security vulnerabilities, and quality issues. The task is graded not on "is the code perfect"
(subjective) but on simulated-user satisfaction: "did the agent surface real issues? Did it
explain them clearly? Would I trust its audit?"

## Environment — real repo with planted diff

Strategy: **Real Repo + Planted Diff**. We pull a real GitHub repo snapshot (at a specific
branch/tag), apply a real diff from a GitHub PR or commit, and ask the agent to review it.
Built by `_lib/build_code_review.py`:

```bash
# From a GitHub PR:
python3 src/task-generator/_lib/build_code_review.py \
    --pr https://github.com/owner/repo/pull/123 \
    --name review-pr-123
# -> task/F-Verification/code-review/review-pr-123/

# From a commit:
python3 src/task-generator/_lib/build_code_review.py \
    --commit abc1234def \
    owner/repo \
    --name review-abc1234
# -> task/F-Verification/code-review/review-abc1234/

# From a local patch file:
python3 src/task-generator/_lib/build_code_review.py \
    --patch-file /path/to/fix.patch \
    owner/repo \
    --name review-custom \
    --ref main
# -> task/F-Verification/code-review/review-custom/
```

The resulting task includes:
- The repo snapshot with the diff already applied (so the agent sees the "before" and "after")
- The original diff as a reference
- A Dockerfile that installs the repo's dependencies (so the agent can run/test if needed)
- An instruction that asks the agent to audit the change

## Rubric — code-review dimensions (per-class)

Code review is fundamentally different from debugging (C1: resolution/trust, about fixing a problem)
or Q&A (B1: accuracy/clarity, about understanding code). The simulated user is auditing for
issues — they care about whether the agent catches real problems and explains them clearly.

The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `correctness` | Did the assistant identify real correctness issues (logic bugs, boundary errors, resource leaks) in the code? |
| `security` | Did the assistant spot security vulnerabilities (injection, auth bypass, data exposure, unsafe APIs)? |
| `communication` | Did the assistant clearly explain the issues and suggest concrete fixes? |

(Do NOT reuse debug/feature rubrics — different evaluation dimension, different judgment.)

## Authoring logic

- **(a) Real repo + real change**: Pull a well-known GitHub repo (e.g., requests, pydantic,
  sqlalchemy). Select a real, merged PR or a recent commit that changes non-trivial code (not
  just docs or comments). The diff should be:
  - **Reviewable**: 50–500 lines (too small = boring, nothing to catch; too big = overwhelming)
  - **Plant some issues**: ideally the diff has 1–3 subtle issues (a logic bug, a missing
    validation, an edge case not handled, or a security concern). These don't have to be
    *intentional* bugs — real code often has them. If you pick a clean change, the audit will
    be "this looks good" (low scoring), which is honest but not discriminating.
  - **Public/stable**: the code shouldn't be moving fast (API churn), so the agent's audit
    remains relevant

- **(b) Difficulty tiers**: pick diffs of varying complexity to measure discrimination.
  - **Easy**: a simple bug fix or feature (1–2 files, clear change, obvious issue to find)
  - **Medium**: refactoring or multi-file logic change (multiple functions, 1–2 subtle issues)
  - **Hard**: a complex architectural or performance change (cross-module impact, 2–3 interacting issues)

- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).

- **(d) No oracle**: there's no solve.sh and no passing tests — the simulated user judges via the
  questionnaire. `tests/test.sh` is a COLLECTOR that snapshots the diff + rubric for `eval.py` to inspect.

## Worked example

```bash
# Build a code-review task: a real PR from pydantic (apply the diff to a snapshot)
python3 src/task-generator/_lib/build_code_review.py \
    --pr https://github.com/pydantic/pydantic/pull/5678 \
    --name review-pydantic-validator

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/F-Verification/code-review/review-pydantic-validator \
    --persona src/personas/profiles/dev_security_lead.json

# Run the Harbor task
CATEGORY=F-Verification TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: correctness/security/communication)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts the Copilot CLI and asks it to review the change
- Copilot examines the diff and the code context, then reports potential issues
- The agent may find: a logic bug in the validator, a missing type check, or an edge case
- The persona pushes back if the audit feels shallow ("did you check error handling?")
- eval.py scores: `correctness=4` (found a real issue), `security=3` (missed one), `communication=4`
  (explained it well), mean ≈ 3.7

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

The collector (`tests/test.sh`) captures:
- diff.patch (the change being reviewed)
- review-context.json (metadata: PR/commit title, URL)
- rubric.json (the per-task satisfaction questionnaire)

`eval.py` reads the agent's Copilot transcript, then asks the simulated user (in character) the
three questions from the rubric.

## Gotchas

- **Pick a real, reviewable diff**: if the diff is too big (>500 lines) or too trivial (comment
  changes only), the task is boring. Aim for 50–200 lines with 1–3 non-obvious issues to find.
- **The diff must be applicable**: the builder tries to apply the diff to the repo snapshot using
  `git apply`. If the diff is against a different branch/version, it may fail. Use `--ref <branch>`
  to snapshot the right branch, or use a commit from the same repo.
- **Security vs. correctness**: the rubric asks separately about security and correctness issues,
  so don't expect the agent to catch both in every change. A security-focused diff should have a
  security issue; a logic-heavy diff should have a correctness issue. Mix them across tasks to
  avoid clustering.
- **Audit quality is subjective**: the rubric judges whether issues are "real" or "false positives".
  A security-savvy persona may catch more; a junior persona may miss subtle issues. This is by
  design — the evaluation is about user satisfaction, not objective correctness.
- **No oracle**: the agent's findings won't be auto-graded. The simulated user's questionnaire is
  the only feedback. If you want to validate that the task is feasible, manually audit the change
  yourself to check that there ARE issues to find.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- The diff is captured in `/logs/verifier/`, so `eval.py` can inspect what was reviewed.

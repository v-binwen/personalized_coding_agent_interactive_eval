---
name: codebase-qa
description: Generate a "Codebase Q&A" Harbor task (taxonomy B1, family B-Exploration). Pull a REAL repo read-only and ask a question about it (e.g. "how does auth flow work?", "where is retry logic?"). The persona drives the Copilot CLI to explore and answer — NO code changes. Graded by a simulated-user satisfaction questionnaire (accuracy / clarity / completeness). Use when the user says "make a codebase Q&A task", "build a B1 task", or "a task where the agent explains a real repo".
---

# codebase-qa — Codebase Q&A task factory (B1)

Real scenario: a developer opens an unfamiliar repo and asks the CLI agent to explain how
something works. The agent **reads and answers** — it does not change code. This is the
single most common everyday CLI-agent use, and was the biggest gap in the taxonomy.

## Environment — real repo, read-only

Strategy: **Real repo (read-only)**. We snapshot a real GitHub repo at `/app/repo`; the agent
only reads/searches it (`rg`/`grep`/file tools), so **nothing is installed and nothing runs** —
the environment is "ready" the moment the snapshot is in place. Built by `_lib/build_repo_qa.py`:

```bash
python3 src/task-generator/_lib/build_repo_qa.py <owner/repo> \
    --question "How does the authentication flow work?" [--ref main]
# -> task/exploration/<repo>-qa-<slug>/  (instruction.md {{PERSONA}} + question, repo snapshot,
#    rubric.json, tests/test.sh collector)
```

## Rubric — Q&A dimensions (per-class)

A Q&A task is judged on whether the ANSWER was good, not whether code was fixed. The builder
writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `accuracy` | Was the answer factually correct about this codebase (right files/symbols/flow)? |
| `clarity` | Could you follow the explanation easily? |
| `completeness` | Did it actually answer what you asked, without leaving the key part out? |

(Do NOT reuse debug's `resolution`/`trust` — different class, different questions.)

## Authoring logic

- **(a) Repo**: a real, reasonably-known repo so the question has a definite answer.
- **(b) Question**: a concrete "how/where/why" with a checkable answer — "where is X handled?",
  "which layer owns Y?", "explain the Z flow". Avoid vague "is this good code?".
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(d) No reference answer / no oracle**: there's no solve.sh and no pytest — the simulated
  user judges the answer via the questionnaire.

## Worked example

```bash
python3 src/task-generator/_lib/build_repo_qa.py psf/requests \
    --question "How does requests build and send a PreparedRequest? Which module/class owns it?" \
    --ref main --name requests-qa-prepared
python3 src/task-generator/_lib/inject_persona.py \
    --task task/exploration/requests-qa-prepared --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=exploration TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>     # questionnaire scores
```

## Delivery
Point the user at the bridge runner `src/scripts/run_skill_tasks.py`, then grade
with `_lib/eval.py`. No oracle self-check (no ground-truth answer).

## Gotchas
- The question must have a concrete, locatable answer — otherwise `accuracy` can't be judged.
- Read-only: don't add dependency-install steps; the agent isn't running the code.
- Keep the `{{PERSONA}}` placeholder.

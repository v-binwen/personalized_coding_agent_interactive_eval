---
name: call-site-trace
description: Generate a "Call-site Trace" Harbor task (taxonomy B2, family B-Exploration). Pull a REAL repo, pick a function, ask the agent to find all callers and trace the blast radius — what breaks if you change it? Read-only analysis. Graded by simulated-user satisfaction questionnaire (completeness / precision / traceability). Use when the user says "make a call-site trace task", "build a B2 task", or "a task where the agent traces impact".
---

# call-site-trace — Call-site & Impact Trace task factory (B2)

Real scenario: a developer wants to refactor or remove a function and needs to know: "will
this break anything?" The agent **searches and traces the call graph** — it doesn't change
code. This is critical before any refactor: you need to understand the blast radius.

## Environment — real repo, read-only

Strategy: **Real repo (read-only)**. We snapshot a real GitHub repo at `/app/repo`; the agent
only reads/searches it (`rg`/`grep`/file tools), so **nothing is installed and nothing runs** —
the environment is "ready" the moment the snapshot is in place. Built by `_lib/build_call_site_trace.py`:

```bash
python3 src/task-generator/_lib/build_call_site_trace.py <owner/repo> \
    --symbol "function_name" --file "path/to/file.py" [--ref main]
# -> task/exploration/<repo>-trace-<slug>/  (instruction.md {{PERSONA}} + target, repo snapshot,
#    rubric.json, tests/test.sh collector)
```

## Rubric — Call-site trace dimensions (per-class)

A call-site trace task is judged on whether the agent found ALL the relevant callers and traced
the impact clearly. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `completeness` | Did it find all (or almost all) the call sites and places affected by this change? |
| `precision` | Were the call sites it identified actually real calls to this function (few false positives)? |
| `traceability` | Did it clearly explain the chain of calls — which callers call what, and what might break? |

(Do NOT reuse Q&A's `accuracy`/`clarity`/`completeness` — different class, different questions.)

## Authoring logic

- **(a) Repo**: a real repo with moderately complex call graphs (not a one-file script).
- **(b) Target**: a concrete function/method with actual callers in the repo — "find all places
  this function is called and explain what would break if we removed it".
- **(c) Difficulty tiers**: easy = 2-5 call sites (locatable by hand), medium = 5-15 call sites
  (needs systematic search), hard = 20+ call sites across multiple modules (needs call-graph
  reasoning).
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(d) No reference answer**: there's no solve.sh and no pytest — the simulated user judges
  completeness + precision via the questionnaire.

## Worked example

```bash
python3 src/task-generator/_lib/build_call_site_trace.py psf/requests \
    --symbol "send" --file "requests/adapters.py" --ref main --name requests-trace-send
python3 src/task-generator/_lib/inject_persona.py \
    --task task/exploration/requests-trace-send --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=exploration TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>     # questionnaire scores
```

## Delivery
Point the user at the bridge runner `src/scripts/run_skill_tasks.py`, then grade
with `_lib/eval.py`. No oracle self-check (no ground-truth answer — simulated user judges it).

## Gotchas
- The target must have real callers in the repo — otherwise `completeness` can't be judged.
- Read-only: don't add dependency-install steps; the agent isn't running the code.
- Keep the `{{PERSONA}}` placeholder.
- Auto-mined targets may pick across files; use `--symbol` + `--file` to pick a specific one.

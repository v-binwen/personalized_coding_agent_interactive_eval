---
name: locate-symbol
description: Generate a "Where does X live" Harbor task (taxonomy B5, family B-Exploration). Pull a REAL repo read-only and ask the agent to locate a file, symbol, or config that owns a behavior (e.g. "where is the retry logic?", "where is auth defined?"). The persona drives the Copilot CLI to search and pinpoint — NO code changes. Graded by simulated-user satisfaction questionnaire (location / precision / justification). Use when the user says "make a locate task", "build a B5 task", or "a task where the agent finds where something lives".
---

# locate-symbol — "Where does X live" task factory (B5)

Real scenario: a developer needs to find where a specific behavior or entity lives in a codebase
— a config file, a function, a class, a module — and needs to understand which file owns it and
why. The agent **searches and locates**, pointing to the exact place. This is distinct from B1
(explain a flow) and B2 (trace callers) — here the focus is **WHERE** something is defined or
lives, and **WHY** it's there.

## Environment — real repo, read-only

Strategy: **Real repo (read-only)**. We snapshot a real GitHub repo at `/app/repo`; the agent
only reads/searches it (`rg`/`grep`/file tools), so **nothing is installed and nothing runs** —
the environment is "ready" the moment the snapshot is in place. Built by `_lib/build_locate_symbol.py`:

```bash
python3 src/task-generator/_lib/build_locate_symbol.py <owner/repo> \
    --target "Where is the retry logic implemented?" [--ref main]
# -> task/exploration/<repo>-locate-<slug>/  (instruction.md {{PERSONA}} + target, repo snapshot,
#    rubric.json, tests/test.sh collector)
```

## Rubric — locate-specific dimensions (per-class)

A locate task is judged on whether the agent found the RIGHT PLACE and could justify it — not
whether it explained a flow or traced all callers. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `location` | Did it identify the correct file(s) and/or symbol(s) where X lives? |
| `precision` | Are the files/symbols it named actually the right ones (few false positives)? |
| `justification` | Did it explain WHY that's where X lives (not just name-drop the file)? |

(Do NOT reuse Q&A's `accuracy`/`clarity` or trace's `traceability` — different locating task,
different questions.)

## Authoring logic

- **(a) Repo**: a real repo with diverse file structure so the locate task has multiple places
  to search.
- **(b) Target**: a concrete entity — file, symbol, config, entrypoint — with a definite,
  locatable home. Examples: "where is the retry logic?", "where is the configuration?",
  "where is the API entrypoint?", "where does the auth flow start?".
- **(c) Difficulty tiers**:
  - **easy** = single-file locate ("find function X in file Y"; answer is one obvious place)
  - **medium** = multi-file ("where does class Z originate and where is it instantiated?")
  - **hard** = entrypoint/config reasoning ("find the config file and explain how it's loaded")
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(d) No reference answer**: there's no solve.sh and no pytest — the simulated user judges
  location + precision + justification via the questionnaire.

## Worked example

```bash
python3 src/task-generator/_lib/build_locate_symbol.py psf/requests \
    --target "Where is the Session class defined and what does it do?" \
    --ref main --name requests-locate-session
python3 src/task-generator/_lib/inject_persona.py \
    --task task/exploration/requests-locate-session --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=exploration TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>     # questionnaire scores
```

## Delivery
Point the user at the bridge runner `src/scripts/run_skill_tasks.py`, then grade
with `_lib/eval.py`. No oracle self-check (no ground-truth answer — simulated user judges it).

## Gotchas
- The target must have a concrete, locatable answer — otherwise `location` can't be judged.
  Avoid vague targets like "where is the good code?"; aim for concrete entities.
- Read-only: don't add dependency-install steps; the agent isn't running the code.
- Keep the `{{PERSONA}}` placeholder.
- Auto-mined targets may pick heuristically (functions, classes, config files); review them
  if you need specific difficulty tiers.

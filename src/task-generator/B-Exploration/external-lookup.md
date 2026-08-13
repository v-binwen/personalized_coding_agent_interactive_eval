---
name: external-lookup
description: Generate an "External Lookup" Harbor task (taxonomy B4, family B-Exploration). The agent searches the internet for documentation, GitHub issues, best practices, or error information to answer a developer question. Read-only research with internet access. Graded by simulated-user satisfaction questionnaire (accuracy_sources / relevance / source_synthesis). Use when the user says "make an external lookup task", "build a B4 task", or "a task where the agent researches online sources".
---

# external-lookup — External Lookup task factory (B4)

Real scenario: a developer has a question that requires searching the internet — "how should I use
X in library Y?", "what does this error mean?", "what's the current best practice for Z?" The agent
**searches the web and synthesizes findings** — it does not change code. This is common in real CLI
usage: people ask coding agents to "search online" for answers all the time.

## Environment — internet-enabled sandbox

Strategy: **Internet-enabled sandbox**. The Dockerfile sets up a minimal Python environment with
`curl`, `jq`, and `ripgrep`, and runs with default Docker bridge networking so the agent can reach
the internet. The agent is given a question and can search freely using the Copilot CLI to fetch
and synthesize online sources.

Built by `_lib/build_external_lookup.py`:

```bash
python3 src/task-generator/_lib/build_external_lookup.py \
    --query "How should I use pytest fixtures properly?" \
    --context "Python testing" \
    --name lookup-pytest-fixtures
# -> task/exploration/<lookup-slug>/  (instruction.md {{PERSONA}} + query, rubric.json,
#    tests/test.sh collector)
```

## Rubric — External lookup dimensions (per-class)

An external lookup task is judged on the QUALITY OF SOURCES and how well the agent synthesized
them, not on the correctness of a code change. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `accuracy_sources` | Did it find accurate, authoritative sources (official docs, real issues, reliable tutorials — not just random blog posts)? |
| `relevance` | Were the sources it found actually relevant to what you asked for (not tangential or misinterpreted)? |
| `source_synthesis` | Did it synthesize across sources well, or just dump links? (pieced together a coherent picture, not scattered findings) |

(Do NOT reuse Q&A's `accuracy`/`clarity`/`completeness` — different class, different questions.)

## Authoring logic

- **(a) Query**: a concrete, real question a developer might ask. Should have checkable answers
  online (official docs, real issues, tutorials, blog posts). Avoid vague questions like "is X good?"
- **(b) Context**: the domain/library/framework (e.g., "Python testing", "aiohttp library",
  "Docker networking"). Helps the agent know where to search.
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(d) No reference answer**: there's no solve.sh and no pytest — the simulated user judges the
  findings via the questionnaire. The agent's transcript IS the answer (it shows what sources it
  found and how it synthesized them).

## Worked example

```bash
python3 src/task-generator/_lib/build_external_lookup.py \
    --query "What does RequestError timeout mean in aiohttp, and how do I handle it?" \
    --context "aiohttp library" \
    --name lookup-aiohttp-timeout
python3 src/task-generator/_lib/inject_persona.py \
    --task task/exploration/lookup-aiohttp-timeout --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=exploration TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>     # questionnaire scores
```

## Delivery

Point the user at the bridge runner `src/scripts/run_skill_tasks.py`, then grade
with `_lib/eval.py`. No oracle self-check (no ground-truth answer — simulated user judges via
questionnaire).

## Gotchas

- The query must be answerable by searching the internet — if it's too niche, the agent may not
  find good sources. Stick to popular libraries and common questions.
- Docker must run with default bridge networking so the agent can reach the internet. This
  typically works out-of-the-box in most CI environments.
- Keep the `{{PERSONA}}` placeholder.
- Judge source quality: cites to official docs, real GitHub issues, or reputable tutorials score
  well. Citations to random blog posts or hallucinated sources don't.

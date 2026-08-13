---
name: prototype-spike
description: Generate a "Prototype Spike" Harbor task (taxonomy H3, family H-Sandbox). Set up a greenfield environment and ask the persona to rough out a working prototype to test an idea's feasibility (e.g., "can we use WASM for this?", "would header-based API versioning work?"). The persona writes throwaway code to prove/disprove the concept — NO production code or tests. Graded by a simulated-user satisfaction questionnaire (feasibility / implementation / iteration). Use when the user says "make a prototype spike task", "build an H3 task", or "a task where the agent proves an architectural idea is feasible".
---

# prototype-spike — Prototype Spike task factory (H3)

Real scenario: a developer has an idea for a feature or architectural approach. They need to
quickly rough out a prototype to prove it's feasible (or find blockers) — not to ship production
code, just to validate the concept. This is throwaway exploration with a concrete goal: "does this
idea actually work?"

## Environment — greenfield scaffold with language runtime

Strategy: **Greenfield Scaffold with Language Runtime**. We provide a clean environment for the
chosen language (Python, JavaScript, Go, Rust) with common libraries pre-installed. The agent
sketches and codes a minimal prototype, runs it to prove the concept, and reports findings. Built
by `_lib/build_prototype_spike.py`:

```bash
python3 src/task-generator/_lib/build_prototype_spike.py \
    --idea "Can we use WASM for the web worker pool?" \
    --context "Our workers are bottlenecked on CPU; exploring whether WASM can help" \
    --language python \
    --success "Create a simple WASM module, load it in Python, call it, and measure latency vs Python" \
    --name spike-wasm-workers
# -> task/H-Sandbox/prototype-spike/spike-wasm-workers/  (instruction.md {{PERSONA}} + idea + criteria,
#    environment with Python + libraries, rubric.json, tests/test.sh collector)
```

## Rubric — prototype evaluation dimensions (per-class)

A prototype spike is not like a feature (A1: resolve/trust), Q&A (B1: accuracy/clarity), or API
probe (H1: accuracy/clarity/completeness). Here the user is judging **whether the prototype proved
the idea is feasible and whether the agent could iterate when issues arose**. The builder writes
this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `feasibility` | Did the prototype clearly prove (or disprove) the feasibility of the idea? |
| `implementation` | Did the prototype actually run and demonstrate the core concept? |
| `iteration` | If the agent hit issues, did they refine/iterate on the prototype to address them? |

(Different from exploration or comprehension — this is about **proving a concept works**, not
explaining one or transforming data.)

## Authoring logic

- **(a) Feature idea or architectural concept**: a clear hypothesis to test. Examples: "use WASM
  for perf", "API versioning via Accept header", "async job queue with Redis", "WebSocket-based
  pub/sub". Should be concrete enough to prototype in <1 hour.
- **(b) Context/motivation**: why are you exploring this? What problem does it solve? (e.g.,
  "workers are CPU-bottlenecked", "URL-based versioning is hard to version"). Helps the agent
  understand trade-offs.
- **(c) Success criteria**: what does a working prototype look like? Be specific: "build one
  endpoint with v1 and v2", "create a WASM module and call it from Python", "spawn 3 workers and
  process 100 jobs". Avoid vague "implement the feature".
- **(d) Language**: Python, JavaScript, Go, or Rust — the agent will prototype in this language.
  Pick based on what's idiomatic for the idea (e.g., Rust for systems, Python for data/ML, JS for
  web).
- **(e) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(f) No reference answer / no oracle**: there's no solve.sh and no pytest — the simulated user
  judges the prototype via the questionnaire. `tests/test.sh` is a COLLECTOR that snapshots the
  code the agent wrote for `eval.py` to inspect.

## Worked example

```bash
# Create a prototype spike task: API versioning via Accept header
python3 src/task-generator/_lib/build_prototype_spike.py \
    --idea "API versioning via Accept header instead of URL path" \
    --context "Our v1/v2/v3 URL structure is hard to manage; exploring if Content-Type is cleaner" \
    --language javascript \
    --success "Build an Express server with /data endpoint that returns v1 or v2 response based on Accept header; show both versions work" \
    --name spike-api-header-versioning

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/H-Sandbox/prototype-spike/spike-api-header-versioning \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=H-Sandbox TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: feasibility/implementation/iteration)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona sketches: "Accept header → middleware → route handler"
- Writes a minimal Express server with `/data` endpoint
- Tests: curl with `Accept: application/json; version=1` → v1 response
- Tests: curl with `Accept: application/json; version=2` → v2 response
- Shows it works — feasibility is proven
- Output is clear: "It works; no blockers. To ship, add error handling + docs."
- eval.py scores: `feasibility=5` (clearly proved), `implementation=5` (code runs),
  `iteration=4` (had one bug, fixed it), mean ≈ 4.7

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the prototype is judged by the simulated user, not by a test suite).

## Gotchas

- The idea must be **concrete and feasible in <1 hour** — "rearchitect our codebase" is too
  vague; "build a mini REST API with one resource" is right. If unsure, ask: "can I describe
  success in one sentence?"
- **Success criteria are crucial**: the agent needs to know when they're done. Vague criteria
  (e.g., "try some ideas") lead to aimless exploration. Specific helps (e.g., "make v1 and v2
  endpoints, show both return different data").
- The language environment should be **runnable in a container** — if the idea requires Docker or
  Kubernetes, you may need a different environment strategy (e.g., based on `build_issue_env.py`
  with orchestration tooling).
- The agent's prototype code (Python, JS, Go, Rust) and logs are captured by the collector for
  `eval.py` to inspect. The questionnaire judges whether the concept is PROVEN FEASIBLE, not
  whether the code is perfect.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- Throwaway code: there are no tests or CI checks — the persona and `eval.py` judge whether the
  prototype proved the idea is sound.
- **Common pitfall**: asking for a "fully working implementation" instead of a "minimal proof of
  concept". Prototype spike is NOT about shipping — it's about proving feasibility fast. Keep the
  scope small.

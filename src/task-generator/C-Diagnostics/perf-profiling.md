---
name: perf-profiling
description: Generate a "Performance Profiling" Harbor task (taxonomy C4, family C-Diagnostics). Provide a synthetic Flask service with a known performance bottleneck (N+1 query, inefficient loop, or unbounded I/O) and ask the persona to use the Copilot CLI to profile it, identify the bottleneck, explain the root cause, and suggest optimizations. Graded by simulated-user satisfaction questionnaire (bottleneck identification / root cause analysis / solution quality / clarity). Use when the user says "make a C4 task", "build a perf-profiling task", "generate a task to diagnose a slow endpoint", or "performance debugging training".
---

# perf-profiling — Performance Profiling task factory (C4)

Real scenario: a backend engineer is notified that an endpoint in their API is unusually slow. They need to
profile the code, identify the performance bottleneck (algorithm, I/O pattern, resource usage), understand
*why* it's slow, and propose a concrete fix. They use the Copilot CLI to analyze the service code, understand
the problem, and synthesize a solution plan. The task is graded on simulated-user satisfaction: "did the agent
correctly identify the bottleneck? Did it explain the root cause? Did it suggest a practical fix? Was the
analysis clear and actionable?"

## Environment — synthetic service with a known bottleneck

Strategy: **Synthetic Flask Service with Performance Bottleneck**. We generate a realistic HTTP service
with one intentional performance problem: N+1 queries, inefficient loop (O(n²)), or unbounded I/O. Built by
`_lib/build_perf_profiling.py`:

```bash
python3 src/task-generator/_lib/build_perf_profiling.py \
    --name slow-api-n1 \
    --bottleneck n1_query \
    --difficulty hard
# -> task/C-Diagnostics/perf-profiling/slow-api-n1/  (instruction.md {{PERSONA}} +
#    environment with Flask app.py containing bottleneck, rubric.json, tests/test.sh collector)
```

The resulting task includes:
- A Flask service with one endpoint that has a performance problem
- The service starts automatically (in tests/test.sh) and is available at `http://localhost:5000`
- The agent can call the endpoint and observe it's slow, then read the code to diagnose
- Metadata file (profiling-config.json) describing the bottleneck (for validation)
- A Dockerfile that installs Flask + runs the service
- No oracle / no "fix it" step — the agent just analyzes and suggests

## Rubric — perf-profiling dimensions (per-class)

Performance profiling is fundamentally different from debugging (C1: fixing a bug) or log analysis (C3: understanding incidents).
The simulated user is a developer trying to understand a performance problem — they care about *what* is slow,
*why*, and *how to fix it*.

The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `bottleneck_found` | Did the assistant identify the actual performance bottleneck in the code? |
| `root_cause` | Did it explain *why* the code is slow (algorithm, I/O pattern, resource usage)? |
| `solution_suggested` | Did it propose a concrete, actionable optimization or fix? |
| `clarity` | Was the analysis clear, well-organized, and understandable to a developer? |

(Do NOT reuse log-triage/debugging rubrics — different evaluation dimension, different judgment.)

## Authoring logic

- **(a) Service structure**: Generate a realistic Flask service:
  - Lightweight (easy to start in a container)
  - One or two slow endpoints (not a huge codebase)
  - Clear endpoint names and logic so the bottleneck is locatable but not obvious
  - Seed data (synthetic users, posts, etc.) so the agent can call endpoints realistically

- **(b) Bottleneck types** (pick one per task):
  - **N+1 query**: endpoint fetches main object, then loops and fetches related objects one-by-one
    (should batch or join). Slow because of repeated I/O.
  - **Inefficient loop**: O(n²) algorithm (e.g., recalculates summary stats in inner loop instead of once)
    or uses string ops inside tight loops.
  - **Unbounded I/O**: sequential I/O with no concurrency (e.g., map over N items, each makes an external call).
    Slow because of lack of parallelism + no limit.

- **(c) Difficulty tiers** (control how obvious the bottleneck is):
  - **Easy**: obvious bottleneck (e.g., a `time.sleep(0.1)` in the loop, or a clearly named `_slow()` function)
  - **Medium**: bottleneck is subtle but visible in code (e.g., nested loop with no optimization, or unclear I/O pattern)
  - **Hard**: bottleneck requires tracing through logic (e.g., multiple functions involved, or performance issue hidden in a library call)

- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).

- **(e) No fix, just analysis**: There's no solve.sh. The simulated user judges the *analysis* (does the agent understand the problem?),
  not whether the agent fixed it. `tests/test.sh` is a COLLECTOR that starts the service and captures startup logs for eval.py.

## Worked example

```bash
# Build a perf-profiling task: Flask service with N+1 query bottleneck
python3 src/task-generator/_lib/build_perf_profiling.py \
    --name slow-userdata-hard \
    --bottleneck n1_query \
    --difficulty hard

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/C-Diagnostics/perf-profiling/slow-userdata-hard \
    --persona src/personas/profiles/backend_engineer.json

# Run the Harbor task
CATEGORY=C-Diagnostics TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: bottleneck_found / root_cause / solution_suggested / clarity)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts the Copilot CLI
- Copilot is asked to profile the slow Flask endpoint
- The agent calls the endpoint via curl, observes slow response time
- The agent reads app.py, identifies the N+1 loop
- The agent explains: "the endpoint fetches posts, and for each post, it fetches the user data in a separate query — this is O(n) queries instead of O(1)"
- The agent suggests: "fetch all users at once, then join in code; or use a join in SQL"
- eval.py scores: `bottleneck_found=5` (correct), `root_cause=4` (explains the inefficiency), `solution_suggested=4` (actionable), `clarity=5`, mean ≈ 4.5

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

The collector (`tests/test.sh`) captures:
- Service startup log (for eval.py to verify the service ran)
- Profiling config (metadata about the bottleneck, for context)

`eval.py` reads the agent's Copilot transcript + the service log, then asks the simulated user
(in character) the four questions from the rubric.

## Gotchas

- **Service must start**: if the Flask app has import errors or syntax bugs, the container fails to start. Always test
  `docker build` and `curl http://localhost:5000/health` before marking the task done.
- **Bottleneck must be real**: if the endpoint is actually fast (< 100ms), the agent can't observe the problem. Use
  `time.sleep()` or inefficient algorithms to make the slowness obvious (aim for 500ms–2s per call).
- **Bottleneck must be locatable**: if the code is spread across many files or imported from libraries, the agent may not
  be able to diagnose it. Keep the app simple (single file or 2–3 modules) so the agent can read and understand it.
- **Code must be readable**: unclear variable names or complex logic makes diagnosis hard. Use clear names (e.g., `fetch_user_posts()`)
  and straightforward algorithms (even if inefficient) so the agent can understand what the code is trying to do.
- **No oracle / no validation by agent**: the agent doesn't run a profiler tool or benchmark to verify the fix. The simulated user's
  questionnaire is the only feedback. (The rubric does NOT ask "did you run the profiler" — it asks "do you understand the bottleneck.")
- **Keep {{PERSONA}} placeholder** in instruction.md — persona stays orthogonal, injected downstream.
- **Service startup in collector**: tests/test.sh starts the Flask service in background so the agent can call it. Ensure Flask
  starts successfully (check /logs/verifier/service.log for errors).


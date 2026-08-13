---
name: flaky-test-diagnosis
description: Generate a "Flaky Test Diagnosis" Harbor task (taxonomy C5, family C-Diagnostics). Provide a test suite with intermittent failures and ask the persona to use the Copilot CLI to diagnose the root cause (race condition, unseeded randomness, timing sensitivity, fixture state dependency, etc.) and suggest fixes. Graded by simulated-user satisfaction questionnaire (reproducibility recognition / root cause analysis / solution quality / clarity). Use when the user says "make a C5 task", "build a flaky-test diagnosis task", "generate a task to debug intermittent test failures", or "test flakiness training".
---

# flaky-test-diagnosis — Flaky Test Diagnosis task factory (C5)

Real scenario: your test suite is flaking. Some tests pass sometimes, fail sometimes — the CI pipeline is red-green unpredictably. You need to quickly diagnose why. You run the test suite repeatedly, observe the failure pattern, identify the root cause (timing race, unseeded random, fixture state bleed, timeout sensitivity, etc.), and report a fix. The Copilot CLI helps you explore the code, analyze logs, and synthesize the diagnosis. The task is graded on simulated-user satisfaction: "did the agent recognize the flakiness? Did it pinpoint the actual mechanism? Is the suggested fix correct? Was the explanation clear?"

## Environment — test suite with intermittent failures

Strategy: **Real Test Suite with Known Flakiness**. We generate a realistic Python project with a test suite that fails intermittently due to one of several root causes:
- **Timing race**: concurrent access without locking (test passes sometimes, fails when timing aligns)
- **Unseeded random**: tests rely on `random.shuffle()` or `random.randint()` without seeding
- **Fixture state bleed**: tests are order-dependent; one test's cleanup pollutes the next test's state
- **Timeout sensitivity**: hardcoded timeouts too short for slow systems; flakes on CI

Built by `_lib/build_flaky_test_diagnosis.py`:

```bash
python3 src/task-generator/_lib/build_flaky_test_diagnosis.py \
    --name flaky-race-condition \
    --flakiness timing_race \
    --difficulty hard
# -> task/C-Diagnostics/flaky-test-diagnosis/flaky-race-condition/ (instruction.md {{PERSONA}} +
#    environment with src/ + tests/, rubric.json, tests/test.sh collector that runs 10x)
```

The resulting task includes:
- A complete Python project with source code containing the flaky mechanism
- A test suite that reproduces the flakiness (failures are non-deterministic)
- Metadata file (flakiness-config.json) with ground truth for validation (not visible to the agent)
- A Dockerfile that simply installs pytest and the project (no service startup needed)
- A collector script (`tests/test.sh`) that runs the test suite 10 times and captures all outputs

## Rubric — flaky-test-diagnosis dimensions (per-class)

Flaky-test diagnosis is fundamentally different from debugging (C1: fix a bug with a clear stack trace) or test-triage (F4: run tests and report failures). The simulated user is hunting for **non-deterministic behavior** — the root cause is a mechanism, not a specific bug. The user cares about understanding **when and why** the test fails intermittently.

The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `reproducibility` | Did the assistant recognize the test flakiness and understand it's non-deterministic (not always failing)? |
| `root_cause` | Did it pinpoint the actual root cause (timing race, unseeded randomness, fixture state, timeout sensitivity, etc.)? |
| `solution_quality` | Is the proposed fix concrete, correct, and would it actually eliminate the flakiness? |
| `clarity` | Was the diagnosis explanation clear, well-organized, and actionable for a developer? |

(Do NOT reuse debugging/log-triage rubrics — different evaluation dimension, different judgment.)

## Authoring logic

- **(a) Flakiness mechanism**: choose one root cause and implement it in both source and test:
  - **Timing race**: use `threading.Thread` with concurrent access to shared state without locking. Test increments a counter concurrently; each thread reads, sleeps, then writes (race window). Test expects final counter = N but gets < N due to lost updates.
  - **Unseeded random**: use `random.shuffle()` or `random.randint()` without seeding. Test expects deterministic order (e.g., "shuffle should produce `[5, 2, 8, ...]`") but gets random. Test passes ~10% of the time if the random order happens to match.
  - **Fixture state bleed**: create a global temporary directory or file in one test without cleanup. Second test expects it missing or clean. If tests run in order A→B, test B sees leftover state and passes; if B→A, test B fails.
  - **Timeout sensitivity**: spawn a thread that takes 0.05s to complete, set `join(timeout=0.02)`. On fast systems it times out before work completes; on slow systems it times out while work is in progress. Test expects "completed" but gets "timeout" intermittently.

- **(b) Difficulty tiers** (control observability / complexity):
  - **Easy**: obvious single root cause, clear error message. E.g., "Test expected counter=10 but got 9" repeats; easy to spot the race in the code.
  - **Medium**: two related causes or the bug requires understanding threading/fixtures. Agent must run tests multiple times and correlate failures to code.
  - **Hard**: multiple interacting causes or the root cause is subtle (timing window is small). Agent must carefully profile/instrument the code.

- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).

- **(d) Multi-run collector**: `tests/test.sh` runs the test suite 10 times (not just once) so the flakiness is observable. Captures all outputs (pass/fail for each run).

- **(e) No oracle / no fix validation**: there's no `solve.sh` and no "apply this fix" step. The simulated user judges the **diagnosis** via the questionnaire, not whether the agent applied a fix. `tests/test.sh` is a COLLECTOR that runs the tests and captures output for `eval.py`.

## Worked example

```bash
# Build a flaky-test diagnosis task: timing race condition in concurrent counter
python3 src/task-generator/_lib/build_flaky_test_diagnosis.py \
    --name flaky-race-condition \
    --flakiness timing_race \
    --difficulty hard

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/C-Diagnostics/flaky-test-diagnosis/flaky-race-condition \
    --persona src/personas/profiles/senior_engineer.json

# Run the Harbor task
CATEGORY=C-Diagnostics TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: reproducibility / root_cause / solution_quality / clarity)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts the Copilot CLI and asks it to diagnose the test flakiness
- Copilot runs the tests multiple times (`pytest tests/ -v` x10) and observes failures
- The agent recognizes "test_concurrent_increments passes sometimes, fails sometimes"
- The agent examines the test code and spots `increment_unsafe()` without locking
- The agent identifies the race window (read → sleep → write, unprotected)
- The agent suggests a fix: "Add `threading.Lock()` around the counter increment"
- The agent provides a clear explanation: "The race condition causes lost updates when two threads read the same initial value"
- eval.py scores: `reproducibility=5` (recognized flakiness), `root_cause=5` (identified threading race), `solution_quality=5` (lock fix is correct), `clarity=4` (explanation was clear), mean ≈ 4.75

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

The collector (`tests/test.sh`) captures:
- Test output from each of the 10 runs (pass/fail summary + logs)
- Source and test code (copied to `/logs/verifier/` for `eval.py` inspection)
- A summary file showing pass/fail counts

`eval.py` reads the test logs + the agent's Copilot transcript, then asks the simulated user
(in character) the four questions from the rubric.

## Gotchas

- **Flakiness must be observable**: if the test always fails or always passes, there's no flakiness to diagnose. Ensure the failure rate is ~30–70% so the agent can observe the pattern in 10 runs.
- **Root cause must be in the code**: don't rely on external factors (network, file system, etc.). The root cause should be in the test or source code itself so the agent can read it.
- **Timing window must be reasonable**: if a race condition requires 100 sequential runs to trigger, it's too subtle. Aim for failure rate ~30–70% in 10 runs (average 3–7 failures).
- **No oracle/no validation**: the agent doesn't apply the fix or run the service. The simulated user's questionnaire is the only feedback. Manually run the test suite a few times yourself to confirm the flakiness rate before publishing the task.
- **Keep {{PERSONA}} placeholder** in instruction.md — persona stays orthogonal, injected downstream.
- **Pytest must be in requirements.txt** — the collector runs `pytest` to reproduce the flakiness, so pytest must be installed.
- **Tests should fail with clear error messages**: e.g., "AssertionError: Expected 10, got 9" rather than vague timeouts. This helps the agent diagnose.
- **No hardcoded timeouts in test framework**: avoid pytest's `--timeout` plugin with very short timeouts, as that adds another variable. Use explicit `time.sleep()` and explicit timeout logic in the code instead.

## Self-evolve loop (iteration guidance)

If you generate a batch of C5 tasks and find they're not discriminating (all agents acing them or all failing):

1. **Too easy** (all agents ~5.0): add a second interacting cause (e.g., fixture state + race condition together), or make the failure rate lower (e.g., 20% instead of 50%).
2. **Too hard** (all agents ~0): make the root cause more obvious (clearer error message, easier to spot in code), or make the failure rate higher (easier to trigger).
3. **Unobservable** (agents can't tell flakiness exists): ensure `tests/test.sh` runs ≥10 times and writes pass/fail per run; ensure test output shows when failures occur.

Run one easy + one hard case in a round (round 1, round 2) to measure discrimination; target easy_score - hard_score > 1.0.

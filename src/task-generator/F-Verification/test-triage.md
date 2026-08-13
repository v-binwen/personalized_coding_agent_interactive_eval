---
name: test-triage
description: Generate a "Run & Triage a Test Suite" Harbor task (taxonomy F4, family F-Verification). Pull a real GitHub repo at a branch with intentional test failures, ask the persona to run the test suite and use the Copilot CLI to understand why tests are failing. Graded by simulated-user satisfaction questionnaire (issue identification / root cause analysis / explanation quality). Use when the user says "make an F4 task", "build a test-triage task", "generate a task to diagnose test failures", or "test suite debugging".
---

# test-triage — Test Triage task factory (F4)

Real scenario: a developer clones a repository where the test suite is known to be failing,
and they need to understand why. They run the tests, see failures, then use the Copilot CLI
to analyze the output, dig into the root causes, and report what needs to be fixed. The task
is graded not on "do you fix the bugs" (that's a separate job) but on simulated-user
satisfaction: "did the agent correctly identify the failures? Did it understand the root
causes? Did it explain them clearly?"

## Environment — real repo with failing test suite

Strategy: **Real Repo with Failing Tests**. We pull a real GitHub repo snapshot (at a
branch/tag where tests are known to fail), and ask the agent to run the test suite and
triage the failures. Built by `_lib/build_test_triage.py`:

```bash
python3 src/task-generator/_lib/build_test_triage.py \
    https://github.com/owner/repo \
    --test-pattern tests/ \
    --expected-failures 5 \
    --name triage-repo-suite
# -> task/F-Verification/test-triage/triage-repo-suite/  (instruction.md {{PERSONA}} +
#    environment with pytest + repo at failing ref, rubric.json, tests/test.sh collector)
```

The resulting task includes:
- A real repo snapshot with tests that are known to fail (not planted bugs, just a branch
  where the suite doesn't pass)
- The test suite ready to run (all deps installed)
- A Dockerfile that installs dependencies and validates the environment
- An instruction that asks the agent to run tests and analyze failures

## Rubric — test-triage dimensions (per-class)

Test triaging is fundamentally different from debugging (C1: resolution/trust, about fixing
a problem) or test writing (F1: coverage/quality, about generating tests). The simulated user
is diagnosing a failing test suite — they care about understanding what's broken and why.

The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `issue_identification` | Did the assistant correctly identify which tests failed and what the failure symptoms were? |
| `root_cause_analysis` | Did it dig into the actual root causes (not just surface-level symptoms) of the test failures? |
| `explanation_quality` | Did it explain the failures clearly and provide actionable insights for fixing them? |

(Do NOT reuse debug/test-writing rubrics — different evaluation dimension, different judgment.)

## Authoring logic

- **(a) Real repo with failing tests**: Pull a well-known GitHub repo and identify a branch,
  tag, or commit where the test suite is known to fail. Criteria:
  - The repo should be **public and stable** (not chasing a moving target)
  - The test suite should be **reasonably runnable** (one `pytest` command, not complex setup)
  - There should be **3–10 failing tests** (too few = trivial, too many = overwhelming)
  - The failures should have **varied root causes** (some logic bugs, some API changes, some
    missing deps) so the agent needs to dig, not just see an obvious pattern

- **(b) Difficulty tiers**: pick repo branches of varying complexity:
  - **Easy**: 2–3 failures with obvious root causes (missing import, type mismatch)
  - **Medium**: 4–6 failures with mixed causes (some logic, some setup, some deprecation)
  - **Hard**: 8–10 failures across multiple modules, with interacting causes or subtle
    behavioral changes

- **(c) Test pattern**: specify which tests to run (`tests/`, `tests/test_*.py`, etc.).
  The agent will run these and analyze the output.

- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).

- **(e) No oracle / no fixes**: there's no solve.sh and no passing tests — the simulated user
  judges the *analysis* via the questionnaire, not whether the agent fixed the bugs.
  `tests/test.sh` is a COLLECTOR that runs pytest, captures output + failure details for
  `eval.py` to inspect.

## Worked example

```bash
# Build a test-triage task: a real branch of a repo where tests are known to fail
python3 src/task-generator/_lib/build_test_triage.py \
    https://github.com/requests/requests \
    --test-pattern tests/ \
    --expected-failures 5 \
    --ref feature-branch-with-regressions \
    --name triage-requests-regressions

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/F-Verification/test-triage/triage-requests-regressions \
    --persona src/personas/profiles/dev_qa_lead.json

# Run the Harbor task
CATEGORY=F-Verification TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: issue_identification/root_cause_analysis/explanation_quality)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts the Copilot CLI and asks it to analyze the failing test suite
- Copilot runs pytest, reads the failure output, and investigates the root causes
- The agent identifies which tests failed, the failure symptoms, and the underlying issues
- The agent provides a clear explanation of what needs to be fixed (e.g., "test X fails
  because function Y changed its signature in module Z")
- eval.py scores: `issue_identification=4` (identified all failures), 
  `root_cause_analysis=4` (understood the underlying problems), 
  `explanation_quality=4` (clear and actionable), mean ≈ 4.0

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

The collector (`tests/test.sh`) captures:
- pytest output (which tests passed/failed/errored + stack traces)
- pytest JSON report (structured failure data)
- Full stderr/stdout for `eval.py` to inspect

`eval.py` reads these artifacts + the agent's Copilot transcript, then asks the simulated user
(in character) the three questions from the rubric.

## Gotchas

- **Pick a real, runnable repo**: if the repo can't be imported or pytest can't run, the
  Dockerfile build fails and the task never runs. Always test that `pytest <pattern>` runs
  (even if tests fail) on a snapshot before passing to the builder.
- **Test suite must be runnable in reasonable time**: if tests take 10+ minutes, the Copilot
  session will timeout before the agent even starts analyzing. Aim for <5 min to run the
  full suite.
- **Failures should be real, not planted**: don't artificially inject bugs into the repo.
  Instead, find a branch/commit where tests naturally fail (e.g., a feature branch that
  broke something, or a ref from a few versions ago that has API drift). Real failures are
  more authentic and reveal whether the agent can diagnose real problems.
- **Avoid trivial failures**: if all failures are "import error: module not found", there's
  nothing to diagnose. Aim for failures that require reading code, understanding the test
  intent, and comparing against implementation.
- **No oracle / no self-check**: the agent won't fix the bugs or run tests again to verify.
  The simulated user's questionnaire is the only feedback. If you want to validate that the
  task is feasible, manually run pytest on the snapshot and check that you can identify 2–3
  root causes yourself.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- The pytest output and JSON report are captured in the collector, so `eval.py` can inspect
  them. Don't worry about organizing them — the collector will find them.

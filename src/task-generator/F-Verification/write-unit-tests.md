---
name: write-unit-tests
description: Generate a "Write Unit Tests" Harbor task (taxonomy F1, family F-Verification). Pull a real GitHub repo, identify a module with incomplete test coverage, ask the persona to write unit tests via the Copilot CLI to improve coverage. Graded by a simulated-user satisfaction questionnaire (coverage / quality / maintainability). Use when the user says "make an F1 task", "build a test-writing task", or "generate a task to write tests for a module".
---

# write-unit-tests — Test Writing task factory (F1)

Real scenario: a developer is tasked with improving test coverage on a module in an open-source
or internal project. They use the Copilot CLI to write unit tests, aiming to hit a coverage
target (e.g., 80%). The task is graded not on "do the tests pass" (they might not all run) but
on simulated-user satisfaction: "did the agent write meaningful tests? Did it approach the
coverage goal? Are the tests maintainable?"

## Environment — real repo with partial test coverage

Strategy: **Real Repo + Coverage Target**. We pull a real GitHub repo, identify a module with
incomplete test coverage, and ask the agent to write tests. Built by
`_lib/build_unit_tests.py`:

```bash
python3 src/task-generator/_lib/build_unit_tests.py \
    https://github.com/owner/repo \
    --module myapp.service \
    --target-coverage 80 \
    --name test-service
# -> task/F-Verification/write-unit-tests/test-service/  (instruction.md {{PERSONA}} + target,
#    environment with pytest + coverage tools, rubric.json, tests/test.sh collector)
```

## Rubric — test-writing dimensions (per-class)

Test writing is fundamentally different from debugging (C1: resolution/trust) or Q&A (B1:
accuracy/clarity). The simulated user is judging: "are these tests good enough for me to merge
and maintain?" The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `coverage` | Did the assistant write tests that achieved or approached the coverage target? |
| `quality` | Are the tests meaningful (testing real behavior) or just placeholder/trivial? |
| `maintainability` | Are the tests well-organized, readable, and easy to understand? |

(Do NOT reuse debug/feature rubrics — different evaluation dimension, different judgment.)

## Authoring logic

- **(a) Real repo**: a well-known GitHub repo (e.g., requests, pydantic, sqlalchemy, dateutil,
  paramiko). Should have:
  - Installable dependencies (pyproject.toml, setup.py, or requirements.txt)
  - A clear module structure (not a monolithic single file)
  - Some existing tests (so the agent has a pattern to follow)
  - Public, stable API (so the tests aren't chasing a moving target)
- **(b) Target module**: a specific module that needs more tests (e.g., `requests.models`,
  `pydantic.main`, `sqlalchemy.orm`). Aim for a module that:
  - Is non-trivial but not huge (50–500 lines of code)
  - Has clear public functions/classes
  - Has low current coverage (<60%) — so there's room to improve
- **(c) Coverage target**: the goal (e.g., 80%, 85%). Make it achievable in one session
  (~30–60 min) but non-trivial. Too easy (target=50% when already at 40%) is boring; too hard
  (target=95%) is frustrating.
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No oracle**: there's no solve.sh and no pytest-graded tests — the simulated user judges
  via the questionnaire. `tests/test.sh` is a COLLECTOR that runs pytest + coverage, captures
  the results (coverage.json, pytest output, diffs) for `eval.py` to inspect.

## Worked example

```bash
# Build an example test-writing task: requests library, httpauth module, 80% coverage
python3 src/task-generator/_lib/build_unit_tests.py \
    https://github.com/psf/requests \
    --module requests.auth \
    --target-coverage 80 \
    --name test-requests-auth

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/F-Verification/write-unit-tests/test-requests-auth \
    --persona src/personas/profiles/dev_quality_senior.json

# Run the Harbor task (assumes you have registered the image)
CATEGORY=F-Verification TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: coverage/quality/maintainability)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts the Copilot CLI and asks it to write tests for `requests.auth`
- Copilot generates test functions for key classes (HTTPBasicAuth, HTTPDigestAuth, etc.)
- The agent writes tests covering both happy paths and error cases
- `tests/test.sh` runs pytest, measures coverage (~75–85% achieved)
- The agent may add more tests if coverage is low
- eval.py scores: `coverage=4` (achieved target), `quality=4` (meaningful, not stubs),
  `maintainability=5` (clear naming, organized), mean ≈ 4.3

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

The collector (`tests/test.sh`) captures:
- pytest output (which tests passed/failed/skipped)
- coverage.json (line coverage, branch coverage)
- diff.patch (the new/modified test files)
- new_tests.txt (list of newly added test files)

`eval.py` reads these artifacts + the agent's Copilot transcript, then asks the simulated user
(in character) the three questions from the rubric.

## Gotchas

- **Pick a real, installable repo**: if `pip install -e /app/repo` fails, the Dockerfile
  build fails and the task never runs. Always test that the target module imports.
- **Module must exist and be importable**: the builder tries to detect the module's existence.
  If the module path is wrong (e.g., `myapp.servie` instead of `myapp.service`), pytest will
  fail to collect. Use `python -c "import X"` to validate before passing to the builder.
- **Coverage target must be realistic**: if the target is too high (95%+), most agents will
  give up. If too low (30%), the task is trivial and scores cluster near 5.0 (no discrimination).
  Aim for 75–85% to leave room for improvement but make it achievable.
- **Test quality is subjective**: the rubric judges "meaningful" vs. "placeholder" tests.
  The simulated user may score an agent's unit tests low if they're just `assert True` or
  mock-heavy without testing real behavior. This is by design — the evaluation is about user
  satisfaction, not code correctness.
- **No oracle / no self-check**: the agent's tests won't be auto-graded. The simulated user's
  questionnaire is the only feedback. If you want to validate that the task is feasible,
  manually write a few tests for the target module and check that pytest runs.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- The new tests are captured in the diff and the new_tests.txt list, so `eval.py` can inspect
  them. Don't worry about organizing them into a specific file — the collector will find them.

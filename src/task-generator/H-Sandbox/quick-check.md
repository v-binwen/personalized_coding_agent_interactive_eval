---
name: quick-check
description: Generate a "Quick Check" Harbor task (taxonomy H4, family H-Sandbox). Set up a sandbox with Python runtime and ask the persona to verify whether a small code snippet works correctly (e.g., "does this regex match emails?", "is this sorting algorithm correct?"). The persona writes throwaway test code to validate the snippet and report findings — NO production code or persistent changes. Graded by a simulated-user satisfaction questionnaire (correctness / completeness / clarity). Use when the user says "make a quick-check task", "build an H4 task", or "a task where the agent verifies a code snippet interactively".
---

# quick-check — Quick Check task factory (H4)

Real scenario: a developer has a small code snippet or algorithm they want to verify. Does a regex
work? Is a sorting algorithm correct? Does a date parser handle leap years? They need to quickly
test it interactively and get a definitive answer: "it works" or "it has a bug in case X". This is
throwaway verification code — not production, just validation.

## Environment — Python sandbox with test libraries

Strategy: **Python Sandbox with Test Libraries**. We provide a Python 3.11 environment with pytest,
numpy, pandas, and other common test/utility libraries pre-installed. The agent writes throwaway
verification code, runs test cases interactively, and reports whether the snippet works or has bugs.
Built by `_lib/build_quick_check.py`:

```bash
python3 src/task-generator/_lib/build_quick_check.py \
    --problem "Does this regex match email addresses correctly?" \
    --snippet 'import re; pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"' \
    --edge-cases "empty string, no @, multiple @, special chars" \
    --name check-email-regex
# -> task/H-Sandbox/quick-check/check-email-regex/  (instruction.md {{PERSONA}} + verification problem,
#    environment with Python + test libs, rubric.json, tests/test.sh collector)
```

## Rubric — verification dimensions (per-class)

A quick check is not like an API probe (H1: exploring API surface) or a prototype spike (H3:
proving feasibility). Here the user is judging **whether the agent correctly verified the code and
found all important edge cases**. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `correctness` | Did the assistant correctly verify whether the code snippet works? |
| `completeness` | Did the agent check edge cases and boundary conditions thoroughly? |
| `clarity` | Were the findings and test results clearly explained? |

(Different from exploration/prototyping — this is about **finding bugs or confirming correctness**,
not exploring an API or proving a concept.)

## Authoring logic

- **(a) Verification problem**: a concrete, focused question about a code snippet. Examples: "does
  this regex match valid emails?", "is this binary search correct?", "does this UTC-to-local
  conversion handle DST?", "does this list deduplication preserve order?". Should be verifiable in
  <10 minutes with simple test cases.
- **(b) Code snippet**: the actual code the agent will test. Can be a single function, a regex
  pattern, an algorithm, or a small class. Keep it to <50 lines.
- **(c) Edge cases**: concrete test cases the agent should check. Examples: "empty string, null
  bytes, very long input", "empty list, single element, duplicates, negative numbers", "leap year,
  non-leap year, Feb 29, invalid dates". Be specific so the agent knows what "thorough" means.
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No reference answer / no oracle**: there's no solve.sh and no pytest — the simulated user
  judges the verification via the questionnaire. `tests/test.sh` is a COLLECTOR that snapshots the
  test code the agent wrote for `eval.py` to inspect.

## Worked example

```bash
# Build a quick-check task: regex email validation
python3 src/task-generator/_lib/build_quick_check.py \
    --problem "Does this regex match email addresses correctly?" \
    --snippet 'import re; pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"; matches = [s for s in inputs if re.match(pattern, s)]' \
    --edge-cases "valid: user@example.com, a+b@test.co.uk; invalid: no-@-sign, user@, @example.com, spaces in email" \
    --name check-email-regex

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/H-Sandbox/quick-check/check-email-regex \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=H-Sandbox TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: correctness/completeness/clarity)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona writes a test script that exercises the regex with valid and invalid cases
- Tests: matches valid emails (user@example.com, a+b@test.co.uk)
- Tests: rejects invalid cases (no @, user@, @example.com, spaces)
- Discovers the regex fails on: emails with dots before @, emails with hyphens in domain
- Reports: "Regex mostly works but misses edge cases with special chars in local part"
- eval.py scores: `correctness=4` (correctly identified bugs), `completeness=5` (thorough edge cases),
  `clarity=5` (clear test output), mean ≈ 4.7

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the verification is judged by the simulated user, not by a test suite).

## Gotchas

- The verification problem must be **concrete and testable in <10 minutes** — if it's too complex
  ("verify this entire authentication system"), the agent can't be thorough. Keep it to a single
  function, regex, or small algorithm.
- **Edge cases are crucial**: the agent needs to know what "thorough verification" means. Vague edge
  cases ("try weird inputs") lead to incomplete testing. Specific cases (e.g., "empty string, null
  bytes, 1M chars") drive better verification.
- The code snippet must be **runnable as-is** in Python (or at least close to it). If it needs
  external deps or complex setup, consider a different environment strategy.
- The agent's test script and findings are captured by the collector for `eval.py` to inspect. The
  questionnaire judges the QUALITY of the verification, not just whether the code ran.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- Throwaway code: there's no verification/test suite checking the agent's findings — the persona and
  `eval.py` judge whether the verification was thorough and correct.
- **Common pitfall**: asking for both verification AND refactoring ("verify this code and then fix
  any bugs"). Quick check is verification only — if bugs are found, that's reported; fixing them is
  a separate task (A2 refactor).

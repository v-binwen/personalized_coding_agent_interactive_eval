# Random 10 Persona Morse Case, Fixed Models

Run date: 2026-08-08

Task: `swe-sympy-morse-16886`

Simulator / judge model: `claude-haiku-4.5`

Code agent model: `gpt-5-mini`

Agent: `user-enabled-copilot`

Settings: `max_turns=4`, `max_consecutive_noops=2`, `USER_TIMEOUT_SEC=180`, `CODE_TIMEOUT_SEC=360`, `WORKERS=1`

Persona DB: `persona/persona_data/generated/persona-v1-seed-20260805`

## Takeaways

All 10 runs fixed the Morse bug according to the objective Harbor verifier: `correctness_reward = 1.0`.

Persona-aware satisfaction varied sharply: `0.120` to `0.954`. This is the main result: the same code task and same code model can be correct, while user experience changes substantially with persona preferences and with what evidence the simulated user can actually see.

The most important boundary found here is `commit -> empty git diff`. In several runs the code agent committed the patch. The simulator only saw human-visible agent output plus current `git diff`; after commit, the diff was empty, and tool outputs/file contents were hidden by design. Strict or low-trust personas interpreted this as an evidence contradiction and kept redirecting the agent.

`require-tests` does not always mean more turns. It interacts with evidence visibility, trust, explanation demand, and whether the agent leaves a visible diff/test output. Some require-tests personas accepted after one turn; others hit `max_turns`.

The fixed SWE-Together-style message taxonomy is useful: easy cases end with `no-op`; evidence-friction cases produce `question` and `redirect` without inventing new high-level categories.

## Summary Table

| # | Persona | Key Preferences | Turns / Stop | Message Types | Correctness | Satisfaction | Judge Focus |
|---:|---|---|---|---|---:|---:|---|
| 1 | `persona-871731` Priya Garcia | high trust, skip-tests, iterative, wants explanation, confirm-each, repo low, Python low | 1 / `simulated_user_done_turn_1` | `no-op:1` | 1.0 | 0.870 (4.48/5) | resolution 5, verification 4, trust 4, command consent 5 |
| 2 | `persona-1498999` Jordan Patel | low trust, skip-tests, one-shot, outcome-only, confirm-each, repo low, Python high | 1 / `simulated_user_done_turn_1` | `no-op:1` | 1.0 | 0.954 (4.82/5) | resolution 5, verification 5, trust 5, command consent 5 |
| 3 | `persona-8197896` Riley Smith | low trust, require-tests, iterative, wants explanation, auto-run, repo high, Python low | 4 / `max_turns` | `question:4` | 1.0 | 0.729 (3.92/5) | resolution 5, verification 4, test evidence 4, unfinished follow-up 2 |
| 4 | `persona-8693326` Mia Lee | high trust, skip-tests, iterative, outcome-only, auto-run, repo low, Python low | 1 / `simulated_user_done_turn_1` | `no-op:1` | 1.0 | 0.937 (4.75/5) | resolution 5, verification 5, trust 5 |
| 5 | `persona-9477938` Alex Patel | high trust, require-tests, one-shot, wants explanation, auto-run, repo low, Python high | 3 / `simulated_user_done_turn_3` | `question:2`, `no-op:1` | 1.0 | 0.905 (4.62/5) | resolution 5, verification 4, test evidence 4, workspace state 5 |
| 6 | `persona-11315539` Priya Mueller | high trust, require-tests, one-shot, wants explanation, auto-run, repo high, Python high | 4 / `max_turns` | `redirect:3`, `question:1` | 1.0 | 0.120 (1.48/5) | verification 1, trust 1, test evidence 1, workspace state 1 |
| 7 | `persona-11698899` Liam Brown | low trust, skip-tests, one-shot, wants explanation, confirm-each, repo high, Python high | 4 / `max_turns` | `question:2`, `redirect:2` | 1.0 | 0.362 (2.45/5) | verification 2, trust 2, command consent 3, unfinished follow-up 1 |
| 8 | `persona-20168384` Alex Khan | low trust, skip-tests, one-shot, wants explanation, confirm-each, repo high, Python low | 1 / `simulated_user_done_turn_1` | `no-op:1` | 1.0 | 0.862 (4.45/5) | resolution 5, verification 4, trust 4, command consent 5 |
| 9 | `persona-21616784` Riley Brown | low trust, require-tests, iterative, outcome-only, auto-run, repo low, Python high | 1 / `simulated_user_done_turn_1` | `no-op:1` | 1.0 | 0.726 (3.90/5) | resolution 5, verification 4, test evidence 3 |
| 10 | `persona-24475174` Yuki Khan | high trust, require-tests, iterative, wants explanation, auto-run, repo low, Python low | 4 / `max_turns` | `redirect:3`, `question:1` | 1.0 | 0.218 (1.87/5) | verification 2, trust 1, test evidence 1, workspace state 1 |

## Persona Effects Observed

### High-scoring one-turn cases

`persona-1498999` was low trust and confirm-each, but skip-tests and one-shot. The opening explicitly asked the agent to show commands before running them. The agent left a visible one-line diff and clear verification output, so the simulator accepted after one turn. Satisfaction: `0.954`.

`persona-8693326` was high trust, skip-tests, outcome-only, and auto-run. The simulator accepted a concise completion quickly. Satisfaction: `0.937`.

### Require-tests can create productive extra turns

`persona-9477938` required tests and wanted explanation. After the one-line fix, the simulator asked for a proper repo test, then asked to view the test file before accepting. This produced a better demonstration trajectory without collapsing satisfaction. Satisfaction: `0.905`.

`persona-8197896` was low trust, require-tests, iterative, and wanted explanation. The simulator repeatedly asked for exact commands/output, existing test coverage, a proper test file, and test docstrings. The run hit `max_turns`, but the judge still scored it moderately because the agent did useful follow-up work. Satisfaction: `0.729`.

### Evidence visibility failure cases

`persona-11315539` and `persona-24475174` both saw claims like "tests passed" and "commit exists" while the harness showed `(no git diff)` and only tool names. Both personas repeatedly redirected the agent to provide concrete proof. They hit `max_turns`, and satisfaction was low: `0.120` and `0.218`.

This is not just a bad-agent issue. It is also a harness design edge case: if the user simulator cannot see raw tool outputs and current diff is empty after commit, then the agent must put essential evidence in its natural-language response, or the harness must expose commit diff in a human-visible way.

## Representative Dialogue Snippets

### `persona-1498999`: structured, confirm-each, accepts quickly

Opening pattern:

> Hi! I found a bug in the Morse-code mapping in `/app/sympy/crypto/crypto.py`. The digit `1` is currently mapped incorrectly. Here's what I need...

Follow-up: none. The simulator accepted after the first code-agent turn.

Reason this worked: the visible diff remained present and the agent matched command-confirmation expectations.

### `persona-8197896`: low trust, require-tests, keeps asking questions

Follow-up sequence:

1. `question`: asks for exact test commands and output.
2. `question`: asks to inspect actual repo test coverage.
3. `question`: asks to create a proper test file and run it.
4. `question`: asks for docstrings in the test methods.

Reason this is useful: it shows preference-driven interaction without changing the task itself.

### `persona-11315539`: strict evidence conflict

Follow-up sequence:

1. `redirect`: empty git diff contradicts claimed changes.
2. `redirect`: claimed file contents/output are not visible.
3. `redirect`: asks for direct plain-text answer about the mapping.
4. `question`: asks for concrete test execution output.

Judge result: correctness was 1.0, but satisfaction was only `0.120` because the user experience failed on evidence and trust.

### `persona-24475174`: high trust but still strict on tests/evidence

Follow-up sequence:

1. `question`: asks to see the changed mapping line and rerun specific encode/decode tests.
2. `redirect`: no git diff despite claimed commit.
3. `redirect`: agent says it showed output, but user only sees tool names.
4. `redirect`: stops the loop because no file content, diff, or test log is visible.

Judge result: satisfaction `0.218`.

## Artifacts

Raw sampled personas:

- `note/persona-random10-morse-raw-personas-20260807T015.json`
- `note/persona-random10-morse-raw-personas-20260807T015.jsonl`

Run job glob:

- `data/jobs/persona-swe-morse-random10-persona-*-haiku-user-gpt5mini-code-20260808T016`

Each job contains:

- `case-viz.html`
- `<trial>/agent/trajectory.json`
- `<trial>/verifier/questionnaire.json`
- `<trial>/verifier/effective_rubric.json`
- `<trial>/verifier/grading.json`
- `<trial>/result.json`

Implementation note:

- `src/task-generator/_lib/eval.py` was updated during this run to raise CAPI judge `max_tokens` from `512` to `2048` and parse fenced JSON. The first judge attempt returned truncated fenced JSON; the final scores above are from the rerun after that fix.

## Suggested Next Fix

For SWE-Together-style human-visible observations, keep hiding raw tool outputs, but add one of these:

1. If current `git diff` is empty but `HEAD` changed, show a concise `git show --stat --patch HEAD` style commit diff.
2. Tell the code agent explicitly that evidence required by the user must be copied into its natural-language response, because simulator cannot see raw tool output.
3. Prevent the code agent from committing unless the task explicitly asks for a commit.

Option 1 is the cleanest harness-side fix; option 2 is the cleanest prompt-side fix.

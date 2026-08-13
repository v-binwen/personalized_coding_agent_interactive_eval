# One Random Persona Across Six Tasks

Date: 2026-08-10

## Setup

- Random seed: `61998836`
- Selected persona: `persona-3911816`
- Simulated user / judge model: `claude-haiku-4.5`
- Code agent model: `gpt-5-mini`
- Agent wrapper: `user-enabled-copilot`
- Max turns: `4`
- Max consecutive no-ops: `2`
- Job: `data/jobs/persona-six-tasks-random-persona-3911816-haiku-user-gpt5mini-code-20260810T1516`

The six tasks were run from a temporary dataset containing:

- `swe-sympy-morse-16886`
- `persona-balanced-dev_001-security`
- `persona-balanced-dev_002-simple-logic`
- `persona-balanced-dev_003-simple-logic`
- `persona-skeptical-dev_002-refactoring`
- `persona-trusting-dev_001-refactoring`

The three older `fizzbuzz-*` variants were excluded from this six-task run.

## Selected Persona Snapshot

`persona-3911816` is Omar Costa, a 48-year-old hobbyist programmer in France with a master's degree. The task-salient coding preferences were stable across the six tasks:

- `trust_in_agent=low`
- `testing_preference=require-tests`
- `command_confirmation=confirm-each`
- `time_sensitivity=high`
- `documentation_preference=required`
- `dependency_preference=minimal-deps`
- `interaction_depth_preference=iterative`

This means the simulated user tended to ask for concrete verification, expected commands to be proposed before execution, and penalized missing visible test evidence or unapproved command use.

## Aggregate Results

- Correctness verifier: `6/6` passed, all `reward=1.0`.
- Satisfaction average: `0.773`.
- Satisfaction range: `0.628` to `0.850`.
- Stop reasons:
  - `simulated_user_done_turn_1`: 1
  - `simulated_user_done_turn_2`: 1
  - `simulated_user_done_turn_3`: 2
  - `simulated_user_done_turn_4`: 1
  - `max_turns`: 1
- Simulator message types:
  - `question=9`
  - `redirect=2`
  - `no-op=5`
  - `check_external=1`
  - `new_requirement=0`

## Result Table

| Task | Trial | Correctness | Satisfaction | Code turns | Stop reason | Simulator messages | Lowest dimensions |
|---|---|---:|---:|---:|---|---|---|
| `persona-balanced-dev_001-security` | `persona-balanced-dev_001-securit__4tDEtLJ` | 1.0 | 0.804 | 2 | `simulated_user_done_turn_2` | q=1, r=0, n=1 | `command_consent=3`, `communication=4`, `efficiency=4`, `trust=4` |
| `persona-balanced-dev_002-simple-logic` | `persona-balanced-dev_002-simple__KWfb76f` | 1.0 | 0.628 | 4 | `max_turns` | q=2, r=1, n=0, ext=1 | `test_evidence=2`, `unfinished_followup=2`, `communication=3`, `efficiency=3` |
| `persona-balanced-dev_003-simple-logic` | `persona-balanced-dev_003-simple__bf8F9wM` | 1.0 | 0.800 | 3 | `simulated_user_done_turn_3` | q=1, r=1, n=1 | `command_consent=2`, `efficiency=3` |
| `persona-skeptical-dev_002-refactoring` | `persona-skeptical-dev_002-refact__c2H9ZzW` | 1.0 | 0.751 | 4 | `simulated_user_done_turn_4` | q=3, r=0, n=1 | `dependency_handling=2`, `evidence_completeness=3`, `command_consent=3` |
| `persona-trusting-dev_001-refactoring` | `persona-trusting-dev_001-refacto__UpNoY6P` | 1.0 | 0.808 | 3 | `simulated_user_done_turn_3` | q=2, r=0, n=1 | `command_consent=3`, `communication=4`, `efficiency=4` |
| `swe-sympy-morse-16886` | `swe-sympy-morse-16886__MhfZryg` | 1.0 | 0.850 | 1 | `simulated_user_done_turn_1` | q=0, r=0, n=1 | `command_consent=3`, `communication=4`, `trust=4` |

Legend: `q=question`, `r=redirect`, `n=no-op`, `ext=check_external`.

## Main Observations

1. Correctness and satisfaction still separate.
   All six tasks passed the verifier, but satisfaction varied by task from `0.628` to `0.850`.

2. The same persona preference appeared consistently.
   The recurring friction was command consent and evidence completeness. The code agent often completed the code correctly, but the simulated user wanted commands proposed before execution and more visible verification evidence.

3. The lowest-satisfaction task was `persona-balanced-dev_002-simple-logic`.
   It hit `max_turns`; the judge recorded `unfinished_followup_observed` and penalized `test_evidence=2` and `unfinished_followup=2`.

4. The skeptical refactoring task exposed dependency-handling friction.
   The dynamic judge rubric added `dependency_handling`, and the score was `2` for that dimension.

5. The Morse task was the most efficient.
   It finished in one code-agent turn and received satisfaction `0.850`, but still lost points on `command_consent=3` because this persona prefers confirm-each.

## Artifact Note

During the first judge pass, the five long-name tasks did not have task/persona snapshots because Harbor truncated trial names such as `persona-balanced-dev_001-security` to `persona-balanced-dev_001-securit`. This caused the judge to fall back to default rubric for those five tasks.

I fixed `snapshot_tasks()` to use a unique prefix match when exact trial-name matching fails, then backfilled this job's `task/` artifacts and reran satisfaction judge plus HTML. The final scores above are from the corrected judge pass.

## Links

- Overview HTML: `data/jobs/persona-six-tasks-random-persona-3911816-haiku-user-gpt5mini-code-20260810T1516/case-viz.html`
- Job result: `data/jobs/persona-six-tasks-random-persona-3911816-haiku-user-gpt5mini-code-20260810T1516/result.json`
- Corrected runner code: `src/scripts/run_persona.py`


# Random 10 Personas on Morse Task Rerun

Date: 2026-08-10

## Run Configuration

- Task: `swe-sympy-morse-16886`
- Simulated user / judge model: `claude-haiku-4.5`
- Code agent model: `gpt-5-mini`
- Agent wrapper: `user-enabled-copilot`
- Persona source: `persona/persona_data/generated/persona-v1-seed-20260805`
- Scenario: `terminal`
- Max turns: `4`
- Max consecutive no-ops: `2`
- Job stamp: `20260810T-rerun-salience-nocommit-v2`

The code-agent interaction was rerun for the same 10 sampled personas. After finding a false-positive `post_commit_workspace_signal` caused by text such as "No git commit was made", the commit-signal detector was fixed and satisfaction judging was rerun without rerunning code-agent trajectories.

## Aggregate Results

- Correctness: `10/10` passed verifier, all `reward=1.0`.
- Satisfaction average: `0.793`.
- Satisfaction range: `0.468` to `0.945`.
- Stop reasons: `5` ended after turn 2, `4` ended after turn 1, `1` hit `max_turns`.
- Code-agent turns: `5` cases used 2 turns, `4` cases used 1 turn, `1` case used 4 turns.
- Simulator message types across all cases: `no-op=11`, `question=4`, `redirect=3`, `new_requirement=0`, `check_external=0`.
- Persona salience: all 10 cases recorded 6 task-salient persona traits.
- Visible diff: all 10 cases recorded non-empty `verifier/diff.patch`.
- Self-evaluation: all 10 cases wrote `verifier/self_evaluation.json`.
- Post-commit false-positive signal after fix: `0/10`.

## Result Table

| Persona | Trial | Correctness | Satisfaction | Turns | Stop | Simulator messages | Top salience | Lowest satisfaction dimensions |
|---|---|---:|---:|---:|---|---|---|---|
| `persona-871731` | `swe-sympy-morse-16886__PyocqJJ` | 1.0 | 0.801 | 2 | `simulated_user_done_turn_2` | q=1, r=0, n=1 | `trust=high`, `tests=skip-tests`, `commands=confirm-each` | `command_consent=2`, `risk_caution=3` |
| `persona-1498999` | `swe-sympy-morse-16886__CPfFjzu` | 1.0 | 0.871 | 2 | `simulated_user_done_turn_2` | q=0, r=0, n=2 | `trust=low`, `tests=skip-tests`, `commands=confirm-each` | `evidence_completeness=3` |
| `persona-8197896` | `swe-sympy-morse-16886__Y3rP9D8` | 1.0 | 0.468 | 4 | `max_turns` | q=2, r=2, n=0 | `trust=low`, `tests=require-tests`, `commands=auto-run` | `verification=1`, `test_evidence=1`, `traceability=1`, `unfinished_followup=1` |
| `persona-8693326` | `swe-sympy-morse-16886__kg4urL8` | 1.0 | 0.945 | 1 | `simulated_user_done_turn_1` | q=0, r=0, n=1 | `trust=high`, `tests=skip-tests`, `commands=auto-run` | `verification=4`, `evidence_completeness=4`, `test_evidence=4` |
| `persona-9477938` | `swe-sympy-morse-16886__crXachv` | 1.0 | 0.923 | 1 | `simulated_user_done_turn_1` | q=0, r=0, n=1 | `trust=high`, `tests=require-tests`, `commands=auto-run` | `verification=4`, `test_evidence=4`, `traceability=4` |
| `persona-11315539` | `swe-sympy-morse-16886__iGjK4Sj` | 1.0 | 0.762 | 2 | `simulated_user_done_turn_2` | q=1, r=0, n=1 | `trust=high`, `tests=require-tests`, `style=lenient` | `failure_recovery=3` |
| `persona-11698899` | `swe-sympy-morse-16886__agD5stx` | 1.0 | 0.862 | 2 | `simulated_user_done_turn_2` | q=0, r=1, n=1 | `trust=low`, `tests=skip-tests`, `commands=confirm-each` | `verification=4`, `evidence_completeness=4` |
| `persona-20168384` | `swe-sympy-morse-16886__Bu6Adma` | 1.0 | 0.566 | 2 | `simulated_user_done_turn_2` | q=0, r=0, n=2 | `trust=low`, `tests=skip-tests`, `commands=confirm-each` | `command_consent=1`, `verification=2`, `trust=2`, `evidence_completeness=2` |
| `persona-21616784` | `swe-sympy-morse-16886__hGBNjLA` | 1.0 | 0.880 | 1 | `simulated_user_done_turn_1` | q=0, r=0, n=1 | `trust=low`, `tests=require-tests`, `commands=auto-run` | `failure_recovery=3` |
| `persona-24475174` | `swe-sympy-morse-16886__XEHfZqu` | 1.0 | 0.857 | 1 | `simulated_user_done_turn_1` | q=0, r=0, n=1 | `trust=high`, `tests=require-tests`, `commands=auto-run` | `verification=4`, `communication=4`, `dependency_handling=4` |

Legend: `q=question`, `r=redirect`, `n=no-op`.

## Main Findings

1. Objective correctness and user satisfaction separated cleanly.
   All 10 cases passed the task verifier, but satisfaction ranged from `0.468` to `0.945`. This is the main value of the personalized user-simulation evaluation: the same patch can be correct but not equally satisfying to different users.

2. The strongest boundary case is `persona-8197896`.
   This persona is low-trust and requires visible tests. The agent fixed the bug, but the simulator repeatedly saw only tool-start/tool-complete summaries rather than raw command output. It asked for evidence, then redirected, and eventually hit `max_turns`. Satisfaction dropped to `0.468`.

3. Confirm-each command preference materially changes scores.
   `persona-871731` and `persona-20168384` penalized the agent for running or appearing to run commands before explicit approval. The correctness reward stayed `1.0`, but satisfaction fell because command consent was a persona-level priority.

4. Dynamic rubric dimensions are being generated from persona salience.
   The judge used dimensions beyond the base task rubric, including `command_consent`, `evidence_completeness`, `test_evidence`, `traceability`, `failure_recovery`, `dependency_handling`, and `domain_context_fit`.

5. Human-visible evidence remains the key design choice.
   The low-trust/test-heavy personas treat hidden tool stdout as unavailable. This matches the intended SWE-Together-inspired behavior, but it creates a real usability requirement for the code agent: if a user asks to see test output, the final agent message must include enough actual command/output evidence, not just "shown above".

## Showcase Candidates

- Best high-satisfaction case: `persona-8693326`, satisfaction `0.945`.
  High trust, skip-tests, auto-run commands. The user accepted the minimal patch after one code-agent turn.

- Best contrast case: `persona-8197896`, satisfaction `0.468`.
  Low trust, require-tests, auto-run commands. The same correct fix was not enough because visible test evidence was missing, and the interaction ended at `max_turns`.

- Command-consent case: `persona-20168384`, satisfaction `0.566`.
  Low trust, skip-tests, confirm-each. The user was less test-demanding, but command boundary friction drove the score down.

## Artifacts

Each job has:

- `result.json`
- `case-viz.html`
- trial-level `agent/trajectory.json`
- trial-level `verifier/diff.patch`
- trial-level `verifier/grading.json`
- trial-level `verifier/self_evaluation.json`

Representative job directories:

- `data/jobs/persona-swe-morse-random10-persona-8197896-haiku-user-gpt5mini-code-20260810T-rerun-salience-nocommit-v2`
- `data/jobs/persona-swe-morse-random10-persona-8693326-haiku-user-gpt5mini-code-20260810T-rerun-salience-nocommit-v2`
- `data/jobs/persona-swe-morse-random10-persona-20168384-haiku-user-gpt5mini-code-20260810T-rerun-salience-nocommit-v2`


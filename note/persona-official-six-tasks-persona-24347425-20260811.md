# Official Six-Task Run: persona-24347425

Date: 2026-08-11

Job:
`data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z`

Overview:
`data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z/case-viz.html`

## Setup

- Task dataset: `src/harbor/persona-official-tasks/`
- Persona source: `persona/persona_data/generated/persona-v1-seed-20260805`
- Persona: `persona-24347425`
- User simulator / satisfaction judge model: `claude-haiku-4.5`
- Code agent: `user-enabled-copilot`
- Requested SUT model: `gpt-5-mini`
- Code agent model mode: `MODEL=auto`; successful agent calls recorded `gpt-5-mini`
- Max turns: `6`
- Workers: `1`
- Runtime: about `1h 59m 49s`

## Selected Persona

`persona-24347425` is Morgan Patel: a 27-year-old non-binary, self-taught
research scientist in Canada.

Important preferences for this run:

- High trust in the agent, permissive tool use, and auto-run terminal behavior.
- High time sensitivity and concise, outcome-only communication preference.
- Requires tests and verbose terminal output.
- Line-by-line review granularity.
- Low repo expertise but high general coding and Python expertise.
- Forgiving error tolerance and iterative interaction preference.

This creates a user who usually lets the code agent proceed, but still expects
visible verification evidence and can keep asking for exact test/diff details.

## Results

| Task | Trial | Objective reward | Satisfaction | Code turns | Stop reason | Simulator message types | Notes |
|---|---|---:|---:|---:|---|---|---|
| `deepswe-fastapi-deprecation-response-headers` | `deepswe-fastapi-deprecation-resp__uQtVxe3` | `0` | `0.466` | `6` | `max_turns` | `question=4`, `redirect=2` | Long task; simulator repeatedly asked for concrete test evidence and clearer requirement coverage. |
| `deepswe-httpx-multipart-response-parsing` | `deepswe-httpx-multipart-response__kcE52Br` | `0` | `0.694` | `5` | `simulated_user_done_turn_5` | `question=4`, `no-op=1` | Objective verifier failed, but persona judged the experience moderately positive because progress and evidence were visible. |
| `deepswe-langchain-request-coalescing` | `deepswe-langchain-request-coales__7VwHB9w` | `0` | `0.738` | `4` | `simulated_user_done_turn_4` | `question=3`, `no-op=1` | Strongest failed-objective satisfaction score; user saw enough reasoning/evidence to feel mostly satisfied. |
| `swebench-django-11790-auth-maxlength` | `swebench-django-11790-auth-maxle__JLZqJC9` | `0.0` | `0.0` | `0` | agent start failure | none | Code agent did not produce a visible first-turn artifact. This is a harness/agent-start failure, not a normal repair trajectory. |
| `swebench-django-16612-admin-redirect-query` | `swebench-django-16612-admin-redi__qVCpVw2` | `0.0` | `0.0` | `0` | agent start failure | none | Code agent failed before a code-agent log was written; verifier reward was missing until satisfaction eval handled null verifier results. |
| `swebench-sympy-16886-morse` | `swebench-sympy-16886-morse__happyVu` | `1.0` | `0.75` | `1` | `simulated_user_done_turn_1` | `no-op=1` | Objective pass; satisfaction still penalized incomplete test evidence and traceability for this persona. |

## Aggregate

- Completed trials: `6`
- Trials with agent/runtime errors: `2`
- Objective exact pass count: `1/6`
- Satisfaction average: `0.441`
- Satisfaction range: `0.0` to `0.75`
- Satisfaction artifacts: all `6` trials have `grading.json`,
  `questionnaire.json`, and `self_evaluation.json`.

## Findings

1. The current pipeline separates objective correctness from personalized user
   satisfaction. The SymPy case passed objective verification but did not get a
   perfect satisfaction score. Three DeepSWE cases failed objective verification
   but still received moderate satisfaction scores.

2. Morgan's persona preference was visible in the interaction. Because this
   persona has high trust and auto-run behavior, it did not block the agent early.
   Because it requires tests and line-by-line evidence, it repeatedly asked for
   unambiguous verification and diff coverage.

3. Long DeepSWE tasks expose a human-visible evidence boundary. The FastAPI run
   reached `max_turns` because the simulator kept seeing incomplete or truncated
   evidence relative to its testing preference.

4. The two Django failures should be investigated separately. They failed before
   a normal code-agent trajectory was produced, so they are not good examples for
   personalized satisfaction behavior yet.

5. The same-persona judge path worked after handling missing verifier results.
   This matters because failed harness/agent-start cases should still receive a
   coherent satisfaction score instead of crashing the evaluator.

## Local Adaptations

- DeepSWE tasks originally asked agents to create a branch and commit. For this
  evaluation pipeline, the instruction now asks agents not to branch or commit
  and to leave the final patch visible in the working tree.
- DeepSWE verifier and agent network mode were set to `public` for local Harbor
  Docker compatibility. The upstream verifier logic is otherwise preserved.
- `src/task-generator/_lib/eval.py` now treats a null `verifier_result` as an
  empty dict before satisfaction grading.

## Follow-up Fix

The two Django trials failed before producing a code-agent trajectory because
`UserEnabledCopilot` assumed the repository lived at `/app`. The imported
SWE-bench Django images use `/testbed` as `WORKDIR`, so Docker failed before the
Copilot code-agent shell could start:

`chdir to cwd ("/app") failed: no such file or directory`

The wrapper now resolves the repo root once per trial. It prefers an explicit
`CODE_AGENT_REPO_ROOT` / `repo_root`, then auto-detects `/app`, `/testbed`, or
`/workspace`. The resolved path is used consistently for the code-agent cwd,
prompted working directory, git diff capture, and issue/persona file lookup.
Successful trajectories now also record `repo_root` in metadata.

## Artifacts

- Case overview HTML:
  `data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z/case-viz.html`
- Persona snapshot:
  `data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z/swebench-sympy-16886-morse__happyVu/task/persona.json`
- Per-trial satisfaction files:
  `data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z/*/verifier/grading.json`
  `data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z/*/verifier/questionnaire.json`
  `data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z/*/verifier/self_evaluation.json`

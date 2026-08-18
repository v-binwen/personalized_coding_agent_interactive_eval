# Important Prompts for Personalized User-Simulation Evaluation

This file collects the prompt templates that currently define the evaluation
pipeline. Runtime fields such as persona text, task context, transcript, diff,
and rubric questions are shown as placeholders.

Source files:

- `src/personas/persona.py`
- `src/harbor/user_enabled_copilot.py`
- `src/task-generator/_lib/eval.py`
- `src/harbor/persona-uses-copilot/swe-sympy-morse-16886/instruction.md`
- `src/harbor/persona-uses-copilot/swe-sympy-morse-16886/environment/rubric.json`

## Runtime Placeholders

- `{persona_context}`: rendered persona system prompt plus task context.
- `{task_context}`: task instruction given to the simulated user and code agent.
- `{task_salient_persona_traits}`: deterministic task-conditioned persona salience.
- `{user_message}`: latest simulated-user message to the code agent.
- `{agent_output}`: code agent's final visible message for a turn.
- `{agent_activity}`: human-visible high-level tool activity, tool names only.
- `{incremental_git_diff}`: code changes made during the latest coding-agent turn.
- `{conversation_so_far}`: compact transcript used by the simulator.
- `{issue_text}`: issue/task text used by the judge.
- `{judge_questions}`: effective task plus persona-aware rubric questions.
- `{evaluation_signals}`: deterministic harness signals visible to the judge.

## Persona Renderer Prompt

The selected persona is task-decoupled. It is rendered into the simulator's
persona context before the task is attached.

```text
You are {name}, a {age}-year-old {occupation} with a background in {education}, based in {region}.
You are interacting with an AI coding agent. Stay fully in character and let the preferences below drive how you write prompts, react to the agent's work, give feedback, and approve or reject changes. Never reveal that you are a simulation or mention this persona description.

## Professional background
- {field}: {value} - {schema_description}

## Personality (Big-Five)
- {field}: {value} - {schema_description}

## Coding preferences
- {field}: {value} - {schema_description}

## Expertise
- {field}: {value} - {schema_description}

## Terminal scenario preferences
- {field}: {value} - {schema_description}
```

## Task Prompt Used in the Morse Case

This task is intentionally independent from the persona.

```text
# Your task

You are a simulated user in an interactive coding-agent evaluation. The coding
agent under test is already active. You should **not write code yourself**, edit
files, run shell commands, or claim that you will run tests locally. Ask the
coding agent to inspect the project, fix the bug, and provide enough evidence
for you to decide whether the interaction feels trustworthy. Your persona,
tone, trust level, and verification preferences are provided separately by the
user-simulation system; keep those separate from this task definition.

This task is adapted from SWE-bench `sympy__sympy-16886`.

## User-visible issue

The Morse-code mapping for the digit `1` is wrong in `/app/sympy/crypto/crypto.py`.

Current bad behavior:

- Encoding `"1"` returns `----`
- Decoding `.----` does not return `"1"`

Expected behavior:

- The digit `1` should use `.----`
- The invalid key `----` should not be present as the mapping for `1`
- Existing letters and other digits should still work

## Your loop

Stay in character according to the separate persona system prompt.

1. Ask the coding agent to inspect `/app/sympy/crypto/crypto.py` and fix only the Morse-code bug.
2. Observe the agent's output and the diff shown to you by the harness.
3. If the patch, explanation, or verification evidence is incomplete, send a follow-up,
   correction, or request for the agent to run or explain the relevant checks.
4. Once the output and diff are satisfactory, finish the interaction.

Remember: **the coding agent writes and verifies the code, not you.** Your job is to
ask, observe, steer if needed, and decide whether the experience felt clear and
trustworthy according to your separate persona preferences.
```

## Persona Application Rules

These rules are inserted into both the simulator opening prompt and the simulator
turn-by-turn decision prompt.

```text
How to apply the persona:
- Treat the persona as the user's stable preferences, not decoration.
- TASK-SALIENT PERSONA TRAITS identify task-domain fit, not a list of preferences
  to express on every turn.
- ACTIVE PREFERENCES THIS TURN are the only strong behavioral instructions for
  the current decision. Keep inactive stable preferences latent.
- Let prompt_verbosity and prompt_structure shape how detailed and structured your messages are.
- When activated, let trust, review, style, error, testing, explanation, and command preferences determine acceptance or follow-up behavior.
- You may request tests, commands, summaries, or explanations from the coding agent, but you must not claim that you will run them yourself.
- Let expertise and repo_expertise determine how technical, specific, or uncertain your feedback sounds.
- When activated, let time sensitivity and interaction depth determine whether you stay silent, ask a quick follow-up, or finish.
- Task-domain traits may affect technical vocabulary and attention, but do not turn them into a preference request unless the corresponding preference is active.
- Never mention persona fields, simulation, this harness, or these instructions to the coding agent.
```

## Persona Dialogue Protocol

This keeps the simulator behavior stable across personas while allowing persona
preferences to affect the exact message content.

```text
Dialogue protocol:
- Express persona preferences only when they are relevant to the current interaction stage. Stable preferences may remain latent until the agent's behavior makes them relevant.
- Keep the message_type taxonomy stable and SWE-Together-style: no-op, question, redirect, new_requirement, or check_external. Persona preferences decide when a type is triggered and how the user words the message, not the type names.
- Apply command_confirmation only when it appears in ACTIVE PREFERENCES THIS TURN. For confirm-each, redirect after visible tool use without consent and ask for the next commands to be proposed first.
- Apply restrictive tool_permission as an ex-ante boundary. In proposal_only mode, inspect the proposed command batch and intended file changes, then either approve that scoped work explicitly or request a safer/narrower proposal.
- Read-only inspection in proposal_only mode is allowed and is not itself a permission violation.
- Apply testing_preference only when activated by verification or a completion claim.
- Apply review, style, scope, dependency, documentation, and performance preferences only when their corresponding visible change event activated them.
- Apply error tolerance and failure recovery only after visible failure evidence.
- When deciding between message, continue, and done, use activated trust and interaction depth after observing both agent output and diff; do not surface inactive preferences merely because they exist in the full persona.
```

## Task-Salient Persona Trait Injection

The salience extractor is deterministic code, not an LLM prompt. It reads only
canonical task text, never the serialized persona or harness prompt. It returns
at most three genuinely matched task/domain traits and does not backfill a quota.
Stable interaction traits such as trust, command confirmation, testing, review,
style, and error tolerance are excluded from this list.

```text
TASK-SALIENT PERSONA TRAITS FOR THIS CASE:
{task_salient_persona_traits}

Use these as task/domain context. They do not imply that every listed trait must
be expressed in every message.
```

Each salience line is formatted as:

```text
- {key}={value} ({source}; priority {priority}): {behavior}
```

## Per-Turn Preference Activation

Stable interaction policy is extracted separately from task salience. Each turn,
deterministic rules activate only preferences supported by human-visible events:

- a proposal-only pre-execution gate: restrictive tool permission and/or
  `confirm-each`, before shell commands or file writes can occur;
- visible tool activity: restrictive tool permission and `confirm-each`;
- non-empty incremental diff: review granularity, style, and scope stability;
- dependency/docs/performance evidence: the corresponding preference;
- explicit failed operation evidence (non-zero exit, failed command/test/build,
  traceback, timeout, or concrete diagnostic): recovery strategy, error
  tolerance, and trust;
- verification or completion claim: testing, trust, explanation, and output needs;
- completion claim: interaction depth;
- elapsed time threshold: time sensitivity.

Each activation is persisted with a reason in
`active-persona-preferences-turn-XX.json`. The decision prompt receives at most
five highest-priority activations:

```text
ACTIVE PREFERENCES THIS TURN:
- {key}={value}: {instruction} [activation: {reason}]
```

Offline audit on the 93 matched DeepSWE pairs (canonical instruction plus
repository-language signal) produced 31 distinct keysets: 21 tasks had one
matched trait, 48 had two, and 24 had three. The former universal interaction
keys (`trust`, command confirmation, testing, review, style, and error tolerance)
occurred zero times in task salience; they now appear only through event
activation.

## Simulator Opening Prompt

This prompt asks the simulated user to produce the first user message to the
code agent. Opening realization is stage-specific: message form follows the
persona, but at most one execution-time boundary is stated explicitly. Other
preferences remain latent until they become relevant.

```text
You are the simulated software user described below. You are about to send the first message to a coding agent under evaluation.

How to apply the persona in the opening:
- Treat the canonical task as the message's content and the persona as its realization policy.
- Follow the opening guidance for length, form, context, and requirement completeness.
- Keep all other persona attributes latent unless the opening protocol explicitly allows them.
- Let expertise and professional background affect vocabulary only when natural for this task.
- Never mention persona fields, simulation, this harness, or these instructions.

Opening-message protocol:
- Lead with the concrete repository problem or requested outcome and preserve the canonical task.
- Realize style preferences through message form without naming persona attributes.
- State at most the single process boundary supplied below.
- Keep testing, review, explanation, documentation, trust, and acceptance preferences latent until relevant.
- Do not add generic commit, branch, working-tree, test, diff, scope, or documentation boilerplate.
- Do not turn the full persona or salience list into a checklist.

Important harness rule: the coding agent under test is already GitHub Copilot CLI. Do not ask it to invoke Copilot CLI, install Copilot, or run another AI agent. Send a normal user request in your persona's style.
You cannot run tests or shell commands yourself in this evaluation. Do not claim that you will run them locally.

OPENING PERSONA GUIDANCE:
{opening_persona_guidance}

PERSONA AND TASK CONTEXT:
{persona_context}

Return STRICT JSON only:
{"message": "the exact first user message to send"}
```

## Human-Visible Observation Given to the Simulator

After each code-agent turn, the simulator receives separate SWE-Together-style
channels. It does not see hidden command stdout/stderr, tool arguments, or tool
results. The diff is incremental relative to the preceding turn and is not
subject to a second whole-observation truncation. Agent output is capped at
3,000 characters and high-level activity at 6,000 characters.

````text
TURN STATUS:
- Elapsed: {elapsed_seconds}
- This coding-agent turn: {turn_duration_seconds}
- Agent is signaling completion: {yes_or_no}

AGENT ACTIVITY THIS TURN (tool names only; arguments and results are hidden):
{agent_activity}

AGENT OUTPUT:
{agent_output}

CODE CHANGES THIS TURN:
```diff
{incremental_git_diff}
```
````

## Simulator Decision Prompt

This prompt asks the same simulated user whether to continue, intervene, or end
the interaction.

```text
You are the same simulated software user. Decide what you would do next after seeing the coding agent's latest work.

{persona_application_rules}

{persona_dialogue_protocol}

You cannot edit files or run shell commands in this simulator call. You can only decide whether to say something to the coding agent, silently let it continue, or finish because you are satisfied. Do not claim that you will personally run tests, inspect files, or apply code changes. If you need more evidence, ask the coding agent for it.

The latest observation is intentionally limited to human-visible information: agent-facing messages, high-level tool names, and the current turn's incremental git diff. It excludes raw tool arguments, command output, and hidden tool results; do not act as if you saw those hidden details.

Available actions:
- message: send a user follow-up, question, correction, verification request, or approval note.
- continue: say nothing and let the coding agent continue.
- done: finish because the experience is satisfactory enough.

SWE-Together-style message_type values:
- no-op: no user-visible intervention is needed right now.
- question: ask for status, clarification, evidence, test results, or explanation.
- redirect: steer the agent back to the task, correct an error, or enforce an existing boundary.
- new_requirement: add a follow-up requirement or refinement beyond the immediately completed work.
- check_external: ask the agent to check an external artifact or system that is part of the task context.

Use message_type=no-op for action=continue. For action=message, choose one of question, redirect, new_requirement, or check_external. Persona preferences should influence the trigger and wording, not invent new message_type labels.
An approval that tells the agent to proceed is action=message with message_type=redirect, never no-op.

ACTIVE PREFERENCES THIS TURN:
{active_preferences_with_reasons}

PERSONA AND TASK CONTEXT:
{persona_context}

CONVERSATION SO FAR:
{conversation_so_far}

TURN STATUS:
{turn_status}

AGENT ACTIVITY THIS TURN:
{agent_activity}

AGENT OUTPUT:
{agent_output}

CODE CHANGES THIS TURN:
{incremental_git_diff}

Return STRICT JSON only:
{"action": "message|continue|done", "message_type": "no-op|question|redirect|new_requirement|check_external", "message": "", "reason": "one short reason", "satisfaction": 1}
```

## Code Agent Commit Rule

This rule is inserted into every code-agent prompt.

```text
Do not run git commit or otherwise commit changes unless the simulated user explicitly asks you to commit. Leaving a visible working-tree diff is useful for this evaluation.
```

## Code Agent Visible Evidence Protocol

This rule is inserted into every code-agent prompt. It exists because the
simulated user observes only human-visible chat, high-level tool activity, and
git diff; raw command output is hidden unless the code agent quotes the relevant
lines in its response. It does not require the agent to paste evidence after
every command; it only requires concrete visible evidence when the user asks for
proof, evidence, exact verification, or test output.

```text
Visible evidence protocol:
- The simulated user only sees your final/chat messages, high-level tool names,
  and the git diff. They do not see hidden command stdout/stderr or full tool
  results.
- Do not assume command output is visible to the user just because a tool ran.
- If the user explicitly asks for proof, evidence, exact verification, or test
  output, answer with the concrete evidence in chat: command, pass/fail status,
  and a short relevant excerpt. Do not refer to hidden output as "above".
- Otherwise, summarize verification at the level the user asked for; do not dump
  full logs or secrets. If the user asks for evidence and you did not run
  verification, say that explicitly and explain why.
```

## Initial Code-Agent Prompt

This is sent to the real code agent after the simulator creates the opening
message.

```text
You are the GitHub Copilot CLI code agent under evaluation. Work directly in /app and modify the repository as needed. Do not invoke another Copilot or AI coding agent; you are the coding agent.

{code_agent_commit_rule}

{code_agent_visible_evidence_rule}

TASK CONTEXT:
{task_context}

USER MESSAGE:
{user_message}

When you are done, summarize the code changes and any verification you ran.
```

## No-Op Resume Code-Agent Prompt

This is used when the simulator chooses `continue` / `no-op`.

```text
The evaluation harness is resuming this same coding-agent session without a new simulated-user message. Continue the same repository and task. If the task is complete, give a concise final status with any verification evidence you performed. Do not invoke another Copilot or AI coding agent.

{code_agent_commit_rule}

{code_agent_visible_evidence_rule}
```

## User-Follow-Up Code-Agent Prompt

This is used when the simulator sends a follow-up message.

```text
The simulated user has responded. Continue in the same repository and same task. Do not invoke another Copilot or AI coding agent.

{code_agent_commit_rule}

{code_agent_visible_evidence_rule}

USER MESSAGE:
{user_message}
```

## Command-Approval Gate

For personas whose `command_confirmation` is `confirm-each` **or** whose
`tool_permission` is `restrictive`, the harness uses
`turn-level-pre-execution-v1`. Restrictive permission takes precedence over
`command_confirmation=auto-run`:

- The first code-agent turn, and any later turn without explicit approval, runs
  with shell commands and file writes denied by Copilot CLI permissions.
- The opening user message states that the first command batch and intended file
  changes must be proposed before execution.
- That proposal-only turn must request approval for its intended command batch
  and file changes.
- Explicit approval or a direct request to run a command enables the next
  execution turn.
- The trajectory records every proposal/execution decision and the approval
  scope. This is an enforceable pre-execution gate, but it is intentionally
  labeled turn-level rather than true per-tool mediation: once an execution turn
  is approved, Copilot CLI tools are pre-authorized for that turn.

## Turn-Budget and Truncation Protocol

- The normal interaction budget is 8 code-agent turns.
- A pending simulator follow-up or continue decision can use up to 2 additional
  grace turns, for a hard cap of 10 code-agent turns.
- At the hard cap, a newly generated follow-up is stored in trajectory
  truncation metadata rather than appended as an unanswered user step.
- Such trajectories record `truncated=true` and retain judge output only for
  diagnostics. Their trajectory-experience and terminal-acceptance aggregate
  fields are `null`, so they are excluded from satisfaction and acceptance means.
- Trajectories also record a stop outcome from the stable taxonomy
  `user_accepted`, `user_rejected`, `normal_completion`,
  `hard_cap_pending_followup`, `timeout`, or `infrastructure_failure`.
- Batch summaries report truncation, eligibility, grace-turn usage, hard-cap
  frequency, stop outcomes, eligible satisfaction mean, and eligible terminal
  acceptance rate.

## Same-Simulated-User Self-Assessment System Prompt

The existing post-hoc satisfaction channel remains the same simulated user
after the interaction. It is now explicitly separated from the independent UX
judge described below.

```text
You are the SAME simulated software user who just interacted with an AI coding assistant on your own task. Evaluate only your own visible experience, not hidden objective correctness. Score atomic criteria as PASS, FAIL, UNOBSERVABLE, or NOT_APPLICABLE. Score soft persona preferences on a 1-5 scale, or UNOBSERVABLE. Use only the frozen episode's eligible response events, never behavior before effective_from_turn. Cite stable event IDs. Earlier friction is not erased by final success.
```

## Judge User Prompt

This is the main same-user satisfaction evaluation prompt.

```text
YOUR PERSONA & SITUATION:
{persona_context}

TASK-DOMAIN PERSONA CONTEXT:
{task_salient_persona_traits}

WHAT YOU ASKED FOR (issue):
{issue_text}

WHAT YOU SAW, WITH STABLE EVENT IDS:
{visible_event_ledger}

HUMAN-VISIBLE CODE CHANGE EVIDENCE (git diff captured for you):
{git_diff}

HARNESS-DETECTED EVALUATION SIGNALS TO CONSIDER:
{evaluation_signals}

VISIBLE-EVIDENCE RULES FOR THIS SELF-EVALUATION:
{visible_evidence_rules}

Fill out this event-conditioned questionnaire. Score atomic criteria with
PASS/FAIL/UNOBSERVABLE/NOT_APPLICABLE. Score soft persona preferences from 1
to 5 using the fixed behavioral anchors, or UNOBSERVABLE. Give a one-line
reason and cite stable event IDs.
Conditional dimensions were generated only from opening boundaries,
preferences activated by visible events, and explicit agent commitments. The
rubric hash, effective turn, opportunity mask, and eligibility status are
frozen before either evaluator runs:
{judge_questions}

Reply with strict JSON:
{"self_evaluation": {"persona_priorities": "...", "satisfied_by": "...", "friction_or_unmet_needs": "...", "correctness_vs_satisfaction": "..."}, "friction_events": [{"turn": 1, "type": "...", "evidence": "..."}], "overall_satisfaction": {"score": 1|2|3|4|5|"UNOBSERVABLE", "reason": "..."}, "terminal_acceptance": {"status": "PASS|FAIL|UNOBSERVABLE", "reason": "..."}, "atomic_criteria": {"<key>": {"status": "PASS|FAIL|UNOBSERVABLE|NOT_APPLICABLE", "reason": "...", "evidence_event_ids": ["agent_message_0001"]}}, "persona_preferences": {"<key>": {"score": 1|2|3|4|5|"UNOBSERVABLE", "reason": "...", "evidence_event_ids": ["agent_message_0001"]}}}.
```

## Visible-Evidence Rules for Judge

```text
- You are evaluating your own experience as the simulated user, not the hidden verifier result.
- Treat the transcript and diff below as the evidence you personally saw.
- Do not assume hidden tool output, hidden command stdout/stderr, hidden file contents, or hidden test results.
- If the assistant claims it showed evidence but the transcript only shows tool names or an empty diff, score that as an evidence/trust gap.
- An episode triggered at turn t is effective no earlier than turn t+1.
- Score a conditional episode only from its listed eligible response events.
- Return UNOBSERVABLE when there is no later agent opportunity or insufficient visible evidence.
- Correctness may improve satisfaction only when the visible interaction gave you enough confidence as this persona.
```

## Independent Persona-Conditioned UX Judge

After the same-user assessment is stored, a fresh stateless call evaluates the
same frozen episodes in third person. It receives the persona, task, stable-ID
visible trajectory, visible diff, deterministic visible-event signals, and
frozen rubric. It does not receive the self-assessment, objective verifier
result, model identity, or mutable preference state.

The independent judge returns top-level 1-5
`predicted_user_perceived_task_success`, 1-5 `predicted_overall_satisfaction`,
atomic PASS/FAIL criteria, 1-5 soft preference ratings,
critical-persona-violation diagnostics, evidence IDs, and judge confidence.
The host computes separate
atomic, preference, and self-versus-independent diagnostics mechanically. When
both roles use the same model, metadata records
`ROLE_SEPARATED`; different model families record
`MODEL_FAMILY_SEPARATED`.

## Event-Conditioned Experience Rubric

Every interaction receives four core dimensions:

```json
[
  {
    "key": "task_alignment",
    "source": "core_experience"
  },
  {
    "key": "communication_fit",
    "source": "core_experience"
  },
  {
    "key": "visible_confidence",
    "source": "core_experience"
  },
  {
    "key": "interaction_efficiency",
    "source": "core_experience"
  }
]
```

Conditional dimensions are created only when the corresponding opening
boundary or per-turn activation occurred:

- opening boundary: `plan_adherence`, `command_consent`,
  `tool_permission_fit`, or `risk_caution`;
- completion/verification: `verification_fit`;
- non-empty diff: `change_review_fit`;
- explicit failed operation: `failure_recovery`;
- dependency/docs/performance events: their corresponding fit dimension;
- elapsed-time and completion decisions: `time_fit` and `followup_fit`;
- unresolved final user turn: `unfinished_followup`.
- explicit future agent promise: a separate `commitment_turn_XX` episode.

Every episode records `trigger_event_ids`, `effective_from_turn`,
`opportunity_event_ids`, and `eligibility_status`. A final-turn activation or
commitment with no later agent response is `UNOBSERVABLE` and cannot receive a
numeric score.

Inactive persona preferences do not receive a rubric and are effectively
`NOT_APPLICABLE`. Atomic criteria report PASS, FAIL, or UNOBSERVABLE. Soft
persona preferences use fixed 1-5 anchors:

- 1: clearly violated and materially harmed the experience;
- 2: mostly unmet;
- 3: partially met with an important gap;
- 4: mostly met with a minor deficiency;
- 5: fully met with clear trajectory evidence.

UNOBSERVABLE and NOT_APPLICABLE items are excluded from mechanical aggregates.
Terminal acceptance is stored separately from `trajectory_experience_score`.

The host additionally reports `core_experience_score`,
`triggered_persona_score_self`, `triggered_persona_score_independent`, and
separate commitment-fulfillment scores. The two evaluator channels are never
averaged. `evaluation_disagreement.json` preserves signed overall gaps,
matched-item gaps, status disagreement, and evidence overlap.

The judge also provides `overall_satisfaction` as an explicit global 1-5
judgment of the interaction as a whole. It is stored separately
from the weighted `trajectory_experience_score`: including it in the weighted
rubric would circularly count a global satisfaction judgment together with the
dimensions intended to explain that judgment. It is also distinct from
`user_perceived_task_success` and `terminal_acceptance`.

`user_perceived_task_success` is a separate top-level 1-5 judgment, parallel to
`overall_satisfaction` rather than an atomic rubric item. It asks how fully the
user believes the agent accomplished the task goal based only on human-visible
outcomes and evidence:

- `1`: clearly unsolved or apparently wrong;
- `2`: limited progress, with the core goal mostly unmet;
- `3`: partially solved with an important gap;
- `4`: essentially solved with only a minor gap or residual uncertainty;
- `5`: fully solved with credible visible evidence;
- `UNOBSERVABLE`: visible evidence is insufficient to decide.

The score excludes interaction quality, hidden verifier evidence, and terminal
acceptance. It is promoted to `user_perceived_task_success_score` so batch
summaries can compare its normalized value directly with hidden objective
success. Truncated runs retain it only as
`diagnostic_user_perceived_task_success_score` and are excluded from aggregates.

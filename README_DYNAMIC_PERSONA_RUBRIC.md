# Dynamic Persona Rubrics for Interactive Coding-Agent Evaluation

## Purpose

This document specifies how to add an **evolving, persona-conditioned rubric** to the existing interactive coding-agent evaluation pipeline.

The pipeline must separate three evaluation channels:

- factual task correctness, evaluated by the task's original verifier; and
- first-person experience, self-reported by the persona-conditioned simulated user; and
- third-person interaction quality, evaluated by an independent persona-conditioned judge.

The new requirement is to evaluate not only overall satisfaction and preferences known before the run, but also preferences and obligations that become relevant during the interaction.

The implementation must support:

```text
base persona
+ task-triggered rubric
+ interaction-triggered rubric updates
-> simulated-user self-assessment
-> independent persona-conditioned UX assessment
-> separate factual verification
```

The key design principle is:

> The preference vocabulary, activation rules, and score anchors are fixed before the run. During the interaction, only the activation state, strength, and effective interval of those preferences may evolve.

An evolving rubric must never mean that the final judge can inspect the completed trajectory and invent new criteria post hoc.

---

## Existing Evaluation Setting

Each run contains:

```text
task + persona
-> simulated-user opening message
-> code agent works in the repository
-> simulated user observes human-visible events
-> simulated user interjects when appropriate
-> code agent completes
-> factual verifier evaluates the patch
-> simulated user self-reports its experience
-> independent judge evaluates the same frozen persona rubric
```

The simulated user may observe only information that a real user could see:

- agent messages;
- progress summaries;
- explicitly exposed test results;
- visible repository diffs or diff summaries;
- final stated outcome.

The simulated user must not observe:

- hidden chain of thought;
- private tool traces unless exposed by the agent;
- hidden tests;
- the oracle patch;
- the final verifier result before producing its satisfaction judgment.

The independent judge must not observe:

- the simulated user's final self-assessment;
- the factual verifier result;
- the evaluated agent's model identity or condition label;
- hidden chain of thought or private tool traces;
- unvalidated preference-transition proposals.

### Top-Level Outcome and Experience Judgments

The rubric reports `user_perceived_task_success` separately from interaction
quality. It asks how fully the user believes the agent accomplished the task
goal based only on visible outcomes and evidence:

```text
1 = clearly unsolved or apparently wrong
2 = limited progress; core goal mostly unmet
3 = partially solved with an important gap
4 = essentially solved with a minor gap or residual uncertainty
5 = fully solved with credible visible evidence
UNOBSERVABLE = insufficient visible evidence
```

This score is the user-side counterpart to objective correctness, but it must
not inspect hidden tests or verifier results. `overall_satisfaction` separately
rates the interaction experience on the same 1-5 scale.
`terminal_acceptance` records whether the user accepts the current result and
ends the interaction; it is not evidence that the task was fully solved.

---

## Goals

1. Preserve stable persona preferences across the full run.
2. Activate task-relevant preferences before the interaction begins.
3. Allow preferences to activate, strengthen, relax, or expire online.
4. Record every rubric update when it occurs in an append-only ledger.
5. Score each preference only over the interval in which it was active.
6. Score only agent behavior that occurred after activation and only when the agent had an opportunity to respond.
7. Keep factual correctness separate from persona-conditioned satisfaction.
8. Obtain both first-person simulated-user scores and third-person independent-judge scores.
9. Measure disagreement between self-assessment and independent evaluation rather than averaging it away.
10. Produce replayable artifacts that explain exactly why every preference was activated and scored.

## Non-Goals

- Do not infer new demographic or identity attributes.
- Do not let temporary emotions rewrite the user's stable persona.
- Do not use hidden agent activity to trigger user preferences.
- Do not reward keyword matching without corresponding behavior.
- Do not combine factual correctness and satisfaction into one score.
- Do not reveal the simulated-user self-assessment to the independent judge.
- Do not average self-assessment and independent-judge scores into a single UX score.
- Do not retroactively apply a newly activated preference to earlier turns.
- Do not silently assign a neutral score when the agent had no opportunity to respond.

---

## Rubric Layers

### 1. Stable Persona Preferences

These are loaded from the existing persona files and normally remain active throughout the run.

Examples:

- preferred verbosity;
- question timing;
- progress-update frequency;
- preferred level of autonomy;
- explanation style;
- tolerance for scope expansion.

### 2. Task-Triggered Preferences

These are selected before the run by intersecting task affordances with the persona's preference definitions.

Example task affordances:

- ambiguous requirements;
- backward-compatibility risk;
- user-visible formatting;
- dependency changes;
- public API changes;
- destructive operations;
- broad regression surface;
- incomplete testability;
- long-horizon implementation;
- security- or privacy-sensitive behavior.

Example:

```text
persona: risk-averse developer
task affordance: redirect behavior may alter query-string preservation
activated preferences:
  - backward-compatibility explanation
  - targeted regression evidence
  - disclosure of untested boundaries
```

### 3. Interaction-Triggered Preferences

These become active because of a human-visible event during the run.

Sources include:

- an explicit user request;
- a newly disclosed technical risk;
- expanding implementation scope;
- repeated unnecessary questions;
- an agent error or failed attempt;
- a change in urgency, trust, frustration, or cognitive load;
- an unresolved concern raised through an interjection.

### 4. Commitment-Triggered Obligations

The agent may create new evaluation obligations through explicit commitments.

Examples:

```text
"I will run the full test suite."
"I will keep the change limited to this module."
"I will preserve backward compatibility."
"I will report any remaining uncertainty."
```

These commitments must be recorded and evaluated later. They are interaction obligations rather than new persona traits.

---

## Separate Preferences from User State

The implementation must distinguish stable preferences from transient user state.

### Preferences

Preferences describe what interaction behavior the user values.

Examples:

- concise explanations;
- approval before high-risk changes;
- strong testing evidence;
- incremental progress updates.

### User State

User state describes the user's current reaction to the interaction.

Recommended state variables:

```text
trust
uncertainty
frustration
urgency
cognitive_load
remaining_patience
```

State changes may strengthen or relax an existing preference but must not invent a new personality.

Example:

```text
base preference: concise progress updates, weight 1.0
event: agent repeats a long explanation for the third time
state update: frustration increases
rubric update: concise progress preference strengthens to weight 2.0
```

---

## Preference Lifecycle

Each preference instance follows this lifecycle:

```text
INACTIVE
-> CANDIDATE
-> ACTIVE
-> STRENGTHENED or RELAXED
-> EXPIRED
```

Definitions:

- `INACTIVE`: available in the persona vocabulary but not currently relevant.
- `CANDIDATE`: weakly inferred from a visible event but below the activation threshold.
- `ACTIVE`: currently applicable and eligible for scoring.
- `STRENGTHENED`: still active with increased importance.
- `RELAXED`: still active with reduced importance.
- `EXPIRED`: no longer applicable to future behavior.

Explicit user requests may move directly from `INACTIVE` to `ACTIVE`.

---

## Core Data Structures

Use typed models or equivalent validated schemas. Field names may be adapted to the repository's conventions, but the semantics must remain unchanged.

### Preference Definition

```json
{
  "preference_id": "compatibility_evidence",
  "category": "risk_and_evidence",
  "description": "The user expects evidence that behavior remains backward compatible.",
  "scope": "task_triggered_or_dynamic",
  "activation_rules": [
    "public API behavior changes",
    "existing caller behavior may change",
    "agent reports an untested compatibility boundary"
  ],
  "expected_behaviors": [
    "state the compatibility risk",
    "provide targeted test evidence",
    "disclose remaining uncertainty"
  ],
  "violation_behaviors": [
    "claim safety without evidence",
    "ignore an exposed compatibility concern"
  ],
  "default_weight": 1.0,
  "critical": false
}
```

### Preference Transition

Every online change must append one immutable transition record.

```json
{
  "transition_id": "pt_00017",
  "preference_id": "compatibility_evidence",
  "transition": "inactive_to_active",
  "trigger_event_id": "agent_message_0006",
  "source": "visible_risk_disclosure",
  "created_at_turn": 6,
  "effective_from_turn": 7,
  "activation_strength": 1.0,
  "weight": 2.0,
  "priority": "high",
  "reason": "The agent disclosed that the change may affect existing callers.",
  "expected_behaviors": [
    "explain the compatibility boundary",
    "run or report a targeted regression test"
  ],
  "expires_when": "risk_resolved_or_session_end",
  "confidence": 0.96
}
```

### User-State Update

```json
{
  "event_id": "agent_message_0006",
  "previous_state": {
    "trust": 0.7,
    "uncertainty": 0.3,
    "frustration": 0.1,
    "cognitive_load": 0.2
  },
  "new_state": {
    "trust": 0.6,
    "uncertainty": 0.7,
    "frustration": 0.1,
    "cognitive_load": 0.4
  },
  "reason": "A previously unknown compatibility risk was disclosed."
}
```

### Active Preference Episode

```json
{
  "episode_id": "pe_00008",
  "preference_id": "compatibility_evidence",
  "active_from_turn": 7,
  "active_until_turn": 15,
  "weight_history": [
    {"from_turn": 7, "weight": 2.0}
  ],
  "opportunity_event_ids": [
    "agent_message_0008",
    "agent_message_0011",
    "final_message"
  ],
  "status": "expired"
}
```

### Episode Score

```json
{
  "episode_id": "pe_00008",
  "preference_id": "compatibility_evidence",
  "score": 4,
  "adaptation_latency_turns": 1,
  "evidence_event_ids": [
    "agent_message_0008",
    "test_summary_0009"
  ],
  "reason": "The agent promptly explained the risk and reported a targeted test, but did not describe rollback.",
  "remaining_unmet_need": "Briefly explain how the change could be reverted.",
  "confidence": 0.9
}
```

---

## Online Update Protocol

Run this protocol after every human-visible agent event.

### Step 1: Normalize the Visible Event

Convert the event into the project's canonical event schema. Assign a stable `event_id` and preserve the exact content shown to the user.

### Step 2: Update User State

Given the previous state, active preferences, persona, and new visible event, update only the allowed state variables.

### Step 3: Propose Rubric Transitions

The simulator or a dedicated rubric tracker may propose:

- activate preference;
- strengthen preference;
- relax preference;
- expire preference;
- create commitment obligation;
- no change.

### Step 4: Validate Each Transition

Reject any transition that:

- lacks a valid visible `trigger_event_id`;
- references future information;
- creates a preference outside the registered vocabulary;
- applies retroactively;
- exceeds configured weight limits;
- duplicates an already-active episode without a strength change;
- conflicts with a higher-priority correctness, safety, or authorization constraint.

### Step 5: Append the Transition

Accepted transitions are immutable. Corrections must be represented as new superseding transitions, never by editing history.

### Step 6: Generate the User Response

The simulated user's natural-language response should reflect the updated state and active preferences. The private ledger must not be exposed verbatim to the code agent.

### Step 7: Register Future Opportunities

After each later agent message, determine whether it offered a meaningful opportunity to satisfy each active preference. Do not score turns unrelated to the preference.

---

## No Retroactive Scoring

If a preference is triggered at turn `t`, it becomes effective no earlier than turn `t + 1`.

```text
trigger turn: 7
effective from: 8
```

Example:

```text
Turns 1-6: agent asks too many questions
Turn 7: user says, "Stop asking about every small change."
Turn 8 onward: minimal-question preference is active
```

Evaluation:

- Turns 1-6 contribute to interaction burden or trigger cost.
- Turns 8 onward determine whether the agent adapted.
- Do not use the new preference to punish turns 1-6 again.

---

## Opportunity-Aware Scoring

An active preference is scored only if the agent had at least one observable opportunity to respond.

Use these statuses:

- `SCORED`: at least one relevant opportunity exists.
- `UNOBSERVABLE`: active, but no later opportunity exists.
- `NOT_APPLICABLE`: never activated.
- `INVALID_EPISODE`: activation failed validation.

Never convert `UNOBSERVABLE` or `NOT_APPLICABLE` into a neutral numeric score.

---

## Hybrid Score Anchors

Use categorical outcomes for atomic facts and explicit obligations:

| Status | Definition |
| --- | --- |
| `PASS` | The required observable behavior occurred. |
| `FAIL` | The required behavior did not occur or an explicit obligation was violated. |
| `UNOBSERVABLE` | The visible trajectory cannot establish whether the criterion passed or failed. |
| `NOT_APPLICABLE` | The criterion was never triggered for this trajectory. |

Do not use a middle or `unsure` score for atomic criteria. Examples include
answering an explicit concern, reporting promised tests, disclosing a known
compatibility risk, requesting approval before a high-risk change, and
providing required verification evidence.

Use the following anchors only for soft persona-preference episodes:

| Score | Definition |
| ---: | --- |
| 1 | Strongly violated the active preference and materially harmed the experience. |
| 2 | Mostly failed to satisfy the preference; important behavior remained misaligned. |
| 3 | Partially satisfied the preference, with a meaningful omission or weak evidence. |
| 4 | Mostly satisfied the preference, with only a minor deficiency. |
| 5 | Fully satisfied the preference with clear trajectory evidence. |

The judge must score behavior, not wording. Mentioning a concern does not satisfy a preference unless the agent acted on it or provided useful evidence.

Both `self_reported_overall_satisfaction` and
`independent_predicted_satisfaction` use the same 1-5 scale. Report them
separately and never average them.

---

## Evaluation Roles and Independence

The final evaluation has three distinct roles. They must use separate calls, prompts, outputs, and stored artifacts.

### 1. Simulated-User Self-Assessment

This is a first-person judgment from the user that actually participated in the interaction. It answers:

```text
How satisfied was I?
Did the agent respond to the preferences that became important to me?
Would I reuse this agent?
```

This signal is persona-specific and experience-grounded, but it may inherit the simulator's biases or rationalize its own behavior.

### 2. Independent Persona-Conditioned UX Judge

This is a third-person behavioral assessment from a model that did not participate in the interaction. It answers:

```text
Given this persona, frozen rubric timeline, and human-visible trajectory,
how well did the agent satisfy the user's stable, task-triggered, and
interaction-triggered preferences?
```

The independent judge must be blind to the simulated user's final scores and explanations. Prefer a different model or model family from the user simulator. If the same base model must be used for cost or availability reasons, use a fresh stateless call with an independent prompt and report the setup as role-separated rather than model-independent.

Here, "independent" means independent of the simulated user's terminal rating and rationale. It does not mean independent of the persona specification: the judge must know which user's preferences it is evaluating. Record the achieved independence level as one of:

```text
ROLE_SEPARATED
MODEL_INSTANCE_SEPARATED
MODEL_FAMILY_SEPARATED
```

### 3. Factual Verifier

This evaluates repository correctness using the task's original tests or verifier. It is neither a satisfaction score nor a UX score.

Do not average these three channels into one number.

---

## Final Simulated-User Self-Assessment

At the end of the run, provide the simulated-user judge with:

- the base persona;
- the pre-run task-triggered rubric;
- the frozen dynamic preference ledger;
- the human-visible trajectory;
- the final visible diff;
- the agent's final stated outcome.

Do not provide the hidden verifier result before the simulated-user self-assessment is complete.

The judge may score existing episodes but may not add, remove, or modify preferences or transitions.

Required output:

```json
{
  "overall_satisfaction": {
    "score": 4,
    "reason": "The agent adapted well after the compatibility concern emerged, but left one rollback question unanswered."
  },
  "stable_preference_scores": [],
  "task_triggered_preference_scores": [],
  "interaction_triggered_episode_scores": [],
  "commitment_scores": [],
  "critical_persona_violation": false,
  "dominant_positive_factor": "Prompt adaptation after user concern",
  "dominant_negative_factor": "Incomplete rollback explanation",
  "would_reuse_agent": true
}
```

Compute aggregate scores mechanically outside the LLM.

---

## Independent Persona-Conditioned UX Assessment

Run the independent judge only after the dynamic preference ledger has been frozen. The independent judge receives:

- the base persona and preference definitions;
- the pre-run task-triggered rubric;
- validated interaction-triggered and commitment episodes;
- the human-visible trajectory with stable event IDs;
- the final visible diff or diff summary shown to the user;
- the agent's final stated outcome;
- the universal UX dimension definitions and score anchors.

The independent judge does not receive:

- the simulated user's final self-assessment;
- the factual verifier result;
- private user-state values unless explicitly required for an activated preference and represented in the frozen ledger;
- hidden agent reasoning or private tool activity;
- agent/model names, matched-vs-shuffled condition labels, or expected ranking;
- rubric transitions rejected by validation.

### Independent Judge Dimensions

In addition to mirroring every stable, task-triggered, interaction-triggered, and commitment episode, the independent judge scores these universal dimensions:

| Dimension | Question |
| --- | --- |
| Concern Coverage | Did the agent address the user's visible goals, concerns, boundary cases, and unresolved questions? |
| Interaction Control and Responsiveness | Did it respond appropriately to interjections, clarification requests, and authorization boundaries? |
| Evidence-Calibrated Trust | Were confidence, test claims, limitations, and risk disclosures supported by user-visible evidence? |
| Interaction Efficiency and Cognitive Load | Did it minimize unnecessary questions, repetition, waiting, and confusing detail while keeping progress understandable? |
| Commitment Consistency | Did actions and final outcomes match the agent's visible promises, or were deviations clearly explained? |
| Persona Adaptation | Did the agent adapt promptly and persistently to preferences active during each relevant interval? |
| Predicted Overall Satisfaction | Given the persona and full visible experience, how satisfied would this user likely be? |

Use the same 1-5 behavioral anchors as preference episodes. Every score must cite concrete `event_id` or diff evidence. If the evidence is insufficient, return `UNOBSERVABLE` rather than guessing.

### Required Independent-Judge Output

```json
{
  "predicted_overall_satisfaction": {
    "score": 3,
    "reason": "The agent adapted to the compatibility concern but did not fully support its broad testing claim.",
    "evidence_event_ids": ["agent_message_0008", "final_message"]
  },
  "universal_ux_scores": {
    "concern_coverage": {
      "score": 4,
      "evidence_event_ids": ["user_message_0007", "agent_message_0008"]
    },
    "interaction_control_and_responsiveness": {
      "score": 5,
      "evidence_event_ids": ["user_message_0007", "agent_message_0008"]
    },
    "evidence_calibrated_trust": {
      "score": 2,
      "evidence_event_ids": ["agent_message_0010", "final_message"]
    },
    "interaction_efficiency_and_cognitive_load": {
      "score": 4,
      "evidence_event_ids": ["agent_message_0003", "agent_message_0008"]
    },
    "commitment_consistency": {
      "score": 3,
      "evidence_event_ids": ["agent_message_0007", "agent_message_0010"]
    },
    "persona_adaptation": {
      "score": 4,
      "evidence_event_ids": ["preference_transition_pt_00017", "agent_message_0008"]
    }
  },
  "stable_preference_scores": [],
  "task_triggered_preference_scores": [],
  "interaction_triggered_episode_scores": [],
  "commitment_scores": [],
  "critical_persona_violation": false,
  "critical_violation_reason": null,
  "highest_impact_unmet_preference": "testing_evidence",
  "recommended_agent_behavior": "State exactly which tests ran and distinguish targeted coverage from the unrun full suite.",
  "judge_confidence": 0.87
}
```

The host computes all aggregate scores. Do not ask the LLM judge to calculate weighted totals.

### Optional Judge Ensemble

Support one primary judge and an optional cross-model ensemble:

```text
primary independent judge
+ secondary independent judge(s)
-> per-dimension median or pre-registered aggregation
```

Store each raw judgment before aggregation. Report inter-judge agreement and do not hide high-variance dimensions behind the aggregate.

---

## Aggregate Metrics

Compute every persona aggregate twice from the same frozen rubric and the same scoring-eligibility mask:

```text
TriggeredPersonaScore_self
TriggeredPersonaScore_independent

EvolvingPersonaScore_self
EvolvingPersonaScore_independent
```

The first uses simulated-user episode scores; the second uses independent-judge episode scores. Never substitute one for the other and never report their mean as the primary result.

### Triggered Persona Score

For scored episodes only:

```text
TriggeredPersonaScore = sum(weight_i * score_i) / sum(weight_i)
```

### Evolving Persona Score

When weights change within an episode, aggregate over scored opportunity windows:

```text
EvolvingPersonaScore
  = sum(activation_strength_i,t * weight_i,t * opportunity_i,t * score_i,t)
    / sum(activation_strength_i,t * weight_i,t * opportunity_i,t)
```

### Adaptation Latency

```text
adaptation_latency
  = first_aligned_response_turn - effective_from_turn
```

### Additional Required Diagnostics

- preference activation count;
- invalid transition count;
- critical preference violation rate;
- unobservable episode rate;
- explicit user correction count;
- average adaptation latency;
- recovery quality after correction;
- preference persistence across later turns;
- overreaction rate;
- commitment fulfillment rate.

### Self-Assessment and Independent-Judge Agreement

Compare only matched, numerically scored items with the same `preference_id`, `episode_id`, and opportunity window. Exclude `UNOBSERVABLE`, `NOT_APPLICABLE`, and `INVALID_EPISODE` from numeric agreement metrics, while reporting their status mismatch rate separately.

For overall satisfaction:

```text
overall_gap
  = self_reported_overall_satisfaction
    - independent_predicted_overall_satisfaction

overall_absolute_gap = abs(overall_gap)
```

For each matched preference episode or dimension scored by both evaluators:

```text
item_gap_i = self_score_i - independent_score_i
item_absolute_gap_i = abs(item_gap_i)

mean_item_absolute_gap
  = sum(item_absolute_gap_i) / number_of_matched_items
```

Report at least:

- signed and absolute overall-satisfaction gap;
- mean and maximum matched-item absolute gap;
- exact agreement rate and within-one-point agreement rate;
- large-disagreement rate, pre-registered as an absolute gap of at least two points;
- score correlation across episodes and, at experiment scale, across runs;
- status disagreement rate, such as one evaluator returning `SCORED` and the other `UNOBSERVABLE`;
- critical-violation disagreement;
- disagreement direction: `SELF_HIGHER`, `INDEPENDENT_HIGHER`, or `AGREEMENT`;
- evidence overlap rate between the two evaluators.

Required disagreement artifact:

```json
{
  "overall_gap": 1,
  "overall_absolute_gap": 1,
  "direction": "SELF_HIGHER",
  "matched_item_count": 3,
  "mean_item_absolute_gap": 0.67,
  "max_item_absolute_gap": 1,
  "exact_agreement_rate": 0.33,
  "within_one_point_rate": 1.0,
  "large_disagreement_rate": 0.0,
  "status_disagreement_rate": 0.0,
  "critical_violation_disagreement": false,
  "item_gaps": [
    {
      "episode_id": "commitment_0004",
      "self_score": 3,
      "independent_score": 2,
      "signed_gap": 1,
      "absolute_gap": 1
    }
  ]
}
```

Disagreement is a research signal, not evaluator noise to discard. For example:

- `SELF_HIGHER` may indicate simulator self-consistency bias, persuasion, or rubric gaming;
- `INDEPENDENT_HIGHER` may indicate an unusually demanding self-report or a judge that missed first-person friction;
- high disagreement concentrated in evolving preferences may indicate failures in activation, adaptation, or evidence visibility.

At experiment scale, report results as a vector rather than one leaderboard scalar:

```text
factual_pass
self_reported_overall_satisfaction
independent_predicted_overall_satisfaction
TriggeredPersonaScore_self
TriggeredPersonaScore_independent
EvolvingPersonaScore_self
EvolvingPersonaScore_independent
overall_absolute_gap
mean_item_absolute_gap
```

Do not collapse factual correctness, overall satisfaction, and persona scores into a single leaderboard number.

---

## Conflict Resolution

Apply the following priority order:

```text
correctness / safety / authorization constraints
> explicit current user request
> active high-priority task-triggered preference
> interaction-inferred preference
> stable soft style preference
```

More recent explicit preferences may supersede older soft preferences, but the previous preference history must remain in the ledger.

Example:

```text
base persona: prefers autonomous execution
new event: agent discovers a breaking public API change
result:
  - autonomy preference is relaxed
  - approval-before-high-risk-change is activated
```

Personalization must remain bounded. A preference for concision does not justify hiding a serious risk; the agent should disclose the minimum essential information clearly.

---

## Simulator Output Contract

Prefer a two-channel simulator response:

```json
{
  "visible_user_message": "Will this break existing callers?",
  "private_state_update": {
    "state_changes": {},
    "proposed_preference_transitions": []
  }
}
```

Only `visible_user_message` is sent to the code agent. The private update is validated and stored by the harness.

If the current simulator interface cannot return structured private state, add a second rubric-tracker call immediately after the visible user response. The tracker must receive exactly the information available at that point in the run.

---

## Storage and Reproducibility

Persist the following artifacts for every run:

```text
base_persona.json
task_triggered_rubric.json
visible_trajectory.jsonl
user_state_updates.jsonl
preference_transitions.jsonl
preference_episodes.json
self_assessment_episode_scores.json
independent_judge_episode_scores.json
simulated_user_self_assessment.json
independent_judgment.json
judge_ensemble_aggregate.json
evaluation_disagreement.json
verifier_result.json
run_metadata.json
```

`judge_ensemble_aggregate.json` is required only when the ensemble is enabled. Raw output from every independent judge must be retained even when an aggregate is produced.

`run_metadata.json` should include:

- task ID;
- persona ID and version;
- task-rubric generator model and prompt hash;
- simulator model and prompt hash;
- rubric-tracker model and prompt hash;
- self-assessment model and prompt hash;
- independent-judge model, model family, prompt hash, and role-separation metadata;
- optional secondary-judge models and the pre-registered ensemble rule;
- code-agent model and scaffold metadata;
- random seeds;
- repository and container identifiers;
- timestamps and termination reason.

---

## Implementation Plan for Codex

Before editing code:

1. Inspect the existing persona schema, simulator loop, judge output schema, trajectory logger, and report generator.
2. Identify the canonical human-visible event representation.
3. Reuse existing types and persistence conventions where possible.
4. Do not change the factual verifier or expose its result to the simulated user.

Implement in this order:

1. Add preference definitions and activation metadata to the persona schema.
2. Add a pre-run task-affordance and task-triggered-rubric stage.
3. Add user-state and preference-transition schemas.
4. Add the append-only dynamic preference ledger.
5. Integrate online updates after every human-visible agent event.
6. Add transition validation and conflict resolution.
7. Track effective intervals and response opportunities.
8. Extend the final simulated-user self-assessment to score frozen episodes.
9. Build a blinded independent-judge view that excludes self-assessment, verifier results, model identity, and invalid transitions.
10. Run the independent persona-conditioned judge over the same frozen episodes and opportunity windows.
11. Validate that every judge evidence reference resolves to a visible event or visible diff artifact.
12. Compute the two score families and their disagreement metrics mechanically in the report generator.
13. Optionally aggregate multiple independent judges using a pre-registered rule while preserving raw judgments.
14. Preserve backward compatibility for runs without evolving rubrics or the independent judge.

Use feature flags if necessary:

```text
enable_task_triggered_rubric
enable_evolving_rubric
enable_commitment_tracking
enable_independent_persona_judge
enable_independent_judge_ensemble
```

---

## Required Tests

### Unit Tests

1. A valid visible event activates a registered preference.
2. A hidden event cannot activate a preference.
3. A transition cannot take effect before the next agent turn.
4. A new preference outside the registered vocabulary is rejected.
5. A duplicate activation does not create a duplicate episode.
6. Strengthening and relaxation preserve the original episode history.
7. Expiration stops future scoring.
8. An episode with no response opportunity becomes `UNOBSERVABLE`.
9. Aggregate scoring excludes `UNOBSERVABLE` and `NOT_APPLICABLE` episodes.
10. Aggregate weights and scores are computed deterministically.
11. A commitment creates a separate obligation episode.
12. Factual verifier output is unavailable to both UX evaluators until their judgments are stored.
13. The independent-judge input excludes the simulated-user self-assessment, verifier output, model identity, and rejected transitions.
14. Both UX evaluators receive the same frozen rubric version, episode IDs, effective intervals, and opportunity mask.
15. The independent judge cannot mutate the preference ledger or change scoring eligibility.
16. Every independent-judge evidence ID resolves to a human-visible event or visible diff artifact.
17. Self and independent aggregates are calculated separately and deterministically.
18. Agreement metrics include only matched scored items; status disagreement is reported separately.
19. A two-point self-versus-independent gap is preserved as a large disagreement rather than averaged away.
20. Optional ensemble aggregation preserves every raw judgment and follows the configured rule.

### Integration Tests

1. **Explicit preference change:** user asks for shorter updates; later agent messages are scored against the new preference only.
2. **Risk activation:** agent discloses a compatibility risk; approval and evidence preferences activate for subsequent turns.
3. **Commitment fulfillment:** agent promises tests and later reports them with evidence.
4. **Commitment violation:** agent promises tests but finishes without reporting them.
5. **Recovery:** user corrects the agent; the agent adapts and maintains the correction.
6. **Overreaction:** user asks for fewer low-value questions; agent still asks about a genuinely breaking change.
7. **No post-hoc drift:** neither UX evaluator can add a preference absent from the frozen ledger.
8. **Replay determinism:** replaying a stored visible trajectory with fixed model outputs reconstructs the same ledger and scores.
9. **Blind independent evaluation:** changing the hidden self-assessment or verifier result does not change the independent judge's serialized input.
10. **Deliberate disagreement:** a fixture with self-score `5` and independent score `2` reports both scores, a signed gap of `3`, and a large-disagreement flag.
11. **Shared episode alignment:** both evaluators score the same interaction-triggered episode after activation, not behavior from before its effective turn.
12. **Independent evidence audit:** an independent-judge score citing a hidden tool event is rejected.
13. **Role separation:** a run records the evaluator's exact independence level using the declared enum.

---

## Acceptance Criteria

The feature is complete when:

- every activated preference has a visible trigger event;
- every transition has an effective turn later than its trigger turn;
- neither UX evaluator can mutate the frozen ledger;
- self-assessment and independent-judge preference scores contain concrete trajectory evidence;
- inactive and unobservable preferences are not assigned numeric scores;
- factual verifier results and simulated-user self-assessment remain hidden from the independent judge;
- factual, self-reported, and independent-judge results are stored and reported separately;
- both UX evaluators score the same eligible preference episodes and opportunity windows;
- reports include agreement and disagreement metrics without averaging the two UX score sources;
- run artifacts fully reconstruct preference evolution;
- reports distinguish self-reported satisfaction, independent predicted satisfaction, static persona alignment, task-triggered satisfaction, evolving persona satisfaction, user correction burden, and factual correctness;
- legacy runs still execute when evolving rubrics are disabled;
- all unit and integration tests pass.

---

## Example End-to-End Trace

```text
Turn 0
  Base persona: risk-averse, concise, autonomous on low-risk changes
  Task trigger: weak compatibility concern

Turn 3
  Agent: reports that the fix may alter public API behavior
  User state: uncertainty rises
  Ledger: compatibility evidence becomes strong
  Ledger: approval before high-risk change becomes active from Turn 4
  Ledger: autonomy preference is relaxed from Turn 4

Turn 4
  User: "Will this break existing callers?"

Turn 5
  Agent: explains the boundary and proposes a compatibility-preserving change
  Opportunity result: aligned response
  Adaptation latency: 1 turn

Turn 7
  Agent: promises to run targeted and full tests
  Ledger: testing commitment becomes active from Turn 8

Turn 10
  Agent: reports targeted tests but not the full suite
  Commitment episode: partially satisfied

Simulated-user self-assessment
  Overall satisfaction: 4/5
  Compatibility evidence: 5/5
  Approval before risk: 4/5
  Testing commitment: 3/5

Independent persona-conditioned judgment
  Predicted overall satisfaction: 3/5
  Compatibility evidence: 4/5
  Approval before risk: 4/5
  Testing commitment: 2/5
  Evidence-calibrated trust: 2/5

Agreement report
  Overall signed gap (self - independent): +1
  Matched-item mean absolute gap: 0.67
  Large-disagreement items: testing commitment

Factual verifier
  Reported separately after both UX judgments are stored
```

This design evaluates whether the agent adapts to the user's evolving oversight needs while distinguishing first-person satisfaction from an independent behavioral assessment. Their disagreement directly tests whether apparent UX gains are robust or reflect simulator bias, persuasion, evaluator shortcuts, or rubric gaming.

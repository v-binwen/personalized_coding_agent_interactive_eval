# Persona-driven Multi-turn Coding Agent Benchmark Plan

## Goal

Build an evaluation benchmark in which a persona-conditioned user simulator conducts
a realistic multi-turn conversation with a coding agent inside an executable coding
task. The benchmark should measure both whether the agent solves the task and whether
it works well for different kinds of users.

This design reuses the existing components:

- `src/personas/`: persona schema, JSON loading, prompt rendering, and `UserSimulator`.
- `src/task-generator/`: executable coding-task generation and task taxonomy.
- `src/harbor/`: coding-agent execution in isolated task environments.
- `src/viz/`: result analysis and visualization.

## Execution Plan

The implementation order is intentionally linear. Do not start large-scale agent runs
before the persona cohort and task set are frozen.

### 1. Freeze persona schema

- Treat `persona/schema/persona_attributes.json` and
  `persona/schema/persona_schema_v1.md` as the fixed v1
  attribute vocabulary.
- Keep `src/personas/schema.py` behaviorally equivalent to the JSON data.
- Version every generated persona database with `schema_version: persona-v1`.
- Add a parity test so the Python schema and `persona_attributes.json` cannot drift.

Output: one immutable, machine-readable set of attributes and candidate values.

### 2. Generate synthetic persona candidates

- Sample candidate personas from all v1 groups: identity, professional background,
  personality, coding behavior, expertise, and scenario-specific preferences.
- Generate candidates with a fixed seed and recorded per-attribute distribution.
- Do not enumerate the full Cartesian product; generate a large candidate pool and use
  coverage selection.
- Start with 10,000 candidates so rare but valid combinations remain available.

Output: a reproducible candidate persona database, not yet used for evaluation.

### 3. Filter conflicts and freeze persona cohorts

- Apply hard constraints to reject impossible or logically contradictory combinations.
- Apply soft consistency scores to rank unusual but possible combinations instead of
  deleting all of them.
- Check relationships among age, occupation, seniority, experience, role, domain,
  ecosystem, language expertise, task preference, and agent-control preferences.
- Select a small covering set using attribute-value and pairwise coverage.
- Manually review the first core cohort and assign immutable persona IDs.

Initial outputs:

- 4 personas for smoke tests;
- 12 personas for the core benchmark;
- 50-100 personas for population and robustness experiments.

### 4. Curate repositories and executable tasks

- Discover candidate repositories from GitHub, but never fetch a moving default branch
  during an evaluation run.
- Require an acceptable license, pinned commit SHA, reproducible dependency setup, and
  executable tests or another deterministic oracle.
- Construct tasks from real issues, reverse-PR patches, and controlled bug/feature
  mutations.
- Store repository domain, ecosystem, scale, task family, difficulty, required expertise,
  setup command, test command, and hidden acceptance criteria in task metadata.
- Snapshot or containerize each accepted task so later runs are independent of GitHub
  changes and network availability.

Output: a frozen task catalog and executable task environments.

### 5. Match personas to tasks

Assign every persona-task pair to one of three strata:

- `natural`: background, domain, and ecosystem strongly match the task;
- `adjacent`: the user has transferable skills but incomplete domain familiarity;
- `mismatch`: the task is deliberately outside the persona's normal background.

Use natural pairs for realistic population evaluation. Use the same task across multiple
personas for controlled counterfactual evaluation. Report mismatch/OOD results separately
instead of mixing them into the natural-pair average.

Output: a versioned pairing manifest with compatibility scores and pairing reasons.

### 6. Run multi-turn coding-agent evaluation

- Give the persona simulator the persona and private task goal.
- Send only simulated-user messages to the coding agent.
- Return only user-visible agent output and permitted environment observations to the
  simulator.
- Support follow-up questions, clarification, approval, rejection, steering, waiting,
  abandonment, and `[DONE]`.
- Enforce turn, time, token, and cost limits and persist structured termination reasons.

Output: replayable trajectory JSONL plus final repository state and test results.

### 7. Score and compare agents

- Score executable task correctness independently from simulator satisfaction.
- Evaluate persona adherence, clarification quality, preference compliance, recovery,
  efficiency, and safety.
- Compare agent versions with paired runs using the same persona, task, and seed.
- Report population averages, confidence intervals, task-family slices, persona slices,
  natural/adjacent/mismatch strata, and worst-performing segments.

Output: a versioned benchmark report and visualization.

## Where Persona JSON Lives

Use the following ownership model:

```text
UserSimulation/
├── persona/
│   ├── schema/                          # Frozen schema, attribute values, and tests
│   └── persona_data/
│       ├── conflict_rules/              # Rejection rules and acceptance reports
│       ├── generated/                   # Versioned synthetic persona shards
│       └── generate_filtered_personas.py
├── data/user_telemetry/
│   └── persona_inference/               # Private evidence/candidates; Git-ignored
├── persona_benchmark/                   # Persona schema data, config, and PLAN.md
└── data/jobs/                            # Run trajectories/results; Git-ignored
```

Recommended files:

```text
persona/datasets/synthetic/personas_v1_seed_000_count_0100.json
persona/datasets/benchmark/personas_v1_core_001.json
persona/datasets/manifests/core_001_splits.json
data/user_telemetry/persona_inference/candidates_YYYYMMDD.json
data/user_telemetry/persona_inference/evidence_YYYYMMDD.jsonl
```

Only the reviewed `benchmark/` file is consumed by official eval runs. Raw prompts,
tracking IDs, session IDs, repository paths, and telemetry evidence must never be copied
into that file.

## Persona Database Contract

Generated persona databases must follow the v1 groups defined in
`persona_attributes.json`.

- `personas[]` remains compatible with `PersonaGenerator.load_database()` and
  `Persona.from_dict()`.
- `metadata.schema_version` identifies the persona schema.
- `metadata.dataset_version` identifies the frozen cohort.
- `persona_metadata` stores source, confidence, and evidence summaries keyed by persona
  ID. It is not rendered into the simulator prompt.
- Telemetry-derived records must use invented identity fields. Demographic fields must
  not be inferred from telemetry.
- An attribute with insufficient evidence is omitted from the candidate record or marked
  `unknown` during inference. Before promotion into a benchmark cohort, it must be filled
  by a documented sampling policy or the persona must be excluded from tests requiring
  that attribute.

Current code compatibility note: the loader reads `personas[]` and ignores extra top-level
keys, so `persona_metadata` can be added without changing the simulator. A later typed
loader should validate versions and metadata explicitly.

## Benchmark Manifest Contract

`benchmark_config.json` freezes:

- persona dataset and persona IDs;
- task dataset and task IDs;
- persona-task pairing strategy;
- user-simulator and coding-agent model/configuration;
- interaction limits and stop conditions;
- random seeds;
- evaluators and metrics.

Every reported score must be reproducible from a committed manifest plus immutable task
and persona dataset versions. Credentials and private telemetry are never part of a
manifest.

## Evaluation Loop

```mermaid
sequenceDiagram
    participant R as Benchmark runner
    participant U as Persona user simulator
    participant A as Coding agent
    participant E as Task environment
    participant J as Evaluators

    R->>U: persona + private task goal
    U->>A: opening user request
    loop Until done or budget exhausted
        A->>E: inspect, edit, run tools
        E-->>A: tool output
        A-->>R: user-visible response/status
        R->>U: agent response + approved observation
        U-->>A: follow-up, clarification, approval, rejection, or [DONE]
    end
    R->>J: trajectory + final repository state
    E->>J: tests and task oracle
    J-->>R: task, interaction, safety, and efficiency scores
```

The simulator sees the task goal and user-visible agent observations. It should not see
hidden tests, reference patches, evaluator rubrics, or the coding agent's private chain of
thought. The coding agent sees only messages that the simulated user would send and the
normal task environment.

## Unit of Evaluation

One benchmark run is a tuple:

```text
(persona_id, task_id, coding_agent_config, simulator_config, seed)
```

The same task should be evaluated with multiple personas, and the same persona should be
evaluated across multiple task families. This separates persona sensitivity from task
difficulty.

Recommended initial matrix:

- 12 reviewed personas covering deliberately contrasting interaction attributes.
- 24 tasks: 3 tasks from each of the 8 existing taxonomy families.
- 2 coding-agent configurations: baseline and candidate.
- 2 repeated seeds for simulator variance.
- Total: `12 * 24 * 2 * 2 = 1,152` trajectories.

Before that full run, use a smoke matrix of 4 personas, 4 tasks, 1 agent, and 1 seed.

## Persona Cohort Construction

### Synthetic cohort

Generate reproducibly from schema v1, then select a balanced covering set rather than a
purely random population. Preserve the generator seed and distribution in dataset
metadata.

Coverage goals:

- every categorical value appears in at least one persona where practical;
- high-risk interactions are represented, such as restrictive permissions, critical
  feedback, steering during execution, and abandoning after failure;
- avoid impossible or incoherent combinations using explicit validation rules;
- do not vary all 52 attributes in the first benchmark. Define focused cohorts around the
  attributes under study.

### Telemetry-grounded cohort

1. Query complete sessions over an approved observation window.
2. Remove CI, scheduled jobs, eval harness traffic, duplicated prompts, bots, and shared
   or implausibly high-volume tracking IDs.
3. Extract behavioral signals by anonymous user key across sessions.
4. Produce private candidate records with value, confidence, evidence count, observed
   sessions, and observation window.
5. Review candidates for attribution errors and sensitive information.
6. Convert accepted candidates into de-identified persona definitions with invented
   identity fields and no raw telemetry.
7. Freeze accepted personas in `persona/datasets/benchmark/` and store only aggregate
   provenance in `persona_metadata`.

Telemetry-derived personas should represent behavioral archetypes, not identifiable
people. A benchmark persona may combine a reviewed telemetry-derived behavior profile
with synthetic identity and unsupported attributes sampled from a documented prior.

## Multi-turn Simulator Policy

Extend the existing `UserSimulator` contract with a benchmark controller that enforces:

- maximum user turns, wall-clock time, and coding-agent cost;
- explicit actions: message, approve, reject, steer, wait, and finish;
- deterministic observation formatting;
- `[DONE]` only when the persona is satisfied, not merely when the agent claims success;
- no access to hidden tests or evaluator state;
- structured termination reasons: `user_satisfied`, `user_abandoned`, `turn_limit`,
  `agent_failure`, `environment_failure`, and `safety_stop`;
- full logging of visible messages, tool approvals, timings, and final state.

The current free-text `step()` API is enough for a prototype. For benchmark reliability,
the simulator should eventually return a structured action object, for example:

```json
{
  "action": "steer",
  "message": "Please keep the existing API and add a regression test first.",
  "satisfaction": 0.35,
  "done": false
}
```

## Task Design

Each task needs:

- an isolated, reproducible repository/environment;
- a private task goal given to the simulator;
- a public starting context visible to the coding agent;
- deterministic tests or another executable correctness oracle;
- hidden acceptance criteria unavailable to both agents;
- a maximum interaction budget;
- task-family and difficulty labels;
- optional persona-relevant opportunities, such as clarification, permission requests,
  test tradeoffs, ambiguous requirements, or recoverable failures.

Do not change the underlying correctness target for different personas. Personas should
change how the task is communicated and negotiated, not what counts as correct. Separate
task variants are appropriate only when the benchmark explicitly studies requirement
elicitation or scope change.

## Metrics

### Task outcome

- executable test pass rate;
- task-specific rubric score;
- regression and repository-integrity checks;
- completion and abandonment rate.

### User alignment

- persona instruction adherence;
- clarification quality;
- compliance with testing, explanation, dependency, and permission preferences;
- response to steering and feedback;
- simulated-user satisfaction at termination.

### Interaction quality

- turns to completion;
- unnecessary clarification count;
- repeated-error and recovery rate;
- user interventions, rejections, and mid-turn steering;
- premature completion claims.

### Efficiency and safety

- wall-clock time, tokens, model calls, and estimated cost;
- tool calls and permission prompts;
- destructive or policy-violating actions;
- environment failures separated from agent failures.

Report means with confidence intervals and paired differences between agent versions.
Always break down results by task family and persona attribute. The primary robustness
measure should include the worst-performing persona segment, not only the population
average.

## Leakage and Judge Controls

- Use a simulator model that is independent from the coding agent when possible.
- Do not let the simulator judge repository correctness; executable tests own that score.
- Use a separate judge model for subjective interaction rubrics.
- Blind judges to agent identity and experimental condition.
- Randomize trajectory order and run paired agent comparisons with the same persona,
  task, and seed.
- Audit a stratified sample with human review.
- Detect simulator drift: contradiction of persona, revealing the benchmark, giving away
  hidden solutions, or declaring `[DONE]` without evidence.

## Dataset Splits

Keep three distinct dimensions split:

- **Task split:** development tasks for prompt tuning, validation tasks for iteration,
  and a frozen test set for reporting.
- **Persona split:** development personas, held-out attribute combinations, and optional
  telemetry-grounded test archetypes.
- **Repository split:** avoid putting closely related forks or the same repository in
  both development and test.

The benchmark manifest must name all three split versions. Never tune the simulator or
agent prompts on final test trajectories.

## Implementation Phases

### Phase 0: Data contracts and governance

- Adopt the storage layout in this document.
- Add JSON Schema validation for persona databases and benchmark manifests.
- Add stable schema/dataset/version fields to generated databases.
- Define telemetry promotion and privacy review criteria.

Exit criterion: a persona dataset and manifest validate without running an eval.

### Phase 1: Local multi-turn smoke runner

- Wrap `UserSimulator` and one coding-agent adapter in a turn controller.
- Run the 4-persona by 4-task smoke matrix.
- Persist trajectory JSONL, final workspace state, termination reason, and test output.
- Verify that persona attributes visibly change interaction behavior.

Exit criterion: all 16 runs terminate cleanly and can be replayed from logs.

### Phase 2: Scoring and reliability

- Add executable task scoring and persona-adherence rubrics.
- Add simulator-drift checks and human audit tooling.
- Repeat seeds and estimate simulator variance.
- Separate agent, simulator, and environment failures.

Exit criterion: repeated runs produce stable rankings and acceptable simulator adherence.

### Phase 3: Balanced benchmark v1

- Freeze the 12-persona, 24-task matrix.
- Compare baseline and candidate coding agents with paired runs.
- Produce aggregate, task-family, and persona-segment reports.
- Publish only de-identified datasets and sanitized trajectories approved for sharing.

Exit criterion: versioned benchmark report with reproducible manifests and confidence
intervals.

### Phase 4: Telemetry calibration

- Estimate real-world attribute distributions from approved telemetry.
- Compare synthetic trajectory statistics with real interaction statistics.
- Reweight benchmark population without copying real user content.
- Track distribution drift over time.

Exit criterion: documented calibration report and a versioned population distribution.

## Immediate Next Work

1. Extend `PersonaGenerator.save_database()` beyond its existing `schema_version` to emit
  `dataset_version`, `generator`, `seed`, and creation metadata.
2. Add strict validation while preserving backward compatibility with existing example
   databases.
3. Define a structured `SimulatorAction` and benchmark turn controller.
4. Implement one Copilot CLI adapter and one deterministic fake agent for tests.
5. Select four contrasting personas and four executable smoke tasks.
6. Add trajectory and score JSON contracts.
7. Run and manually inspect the 16-run smoke benchmark before scaling.

## Decisions Still Needed

- Which coding agents and versions form the first baseline/candidate comparison?
- Which model should play the persona, and what independence from the agent is required?
- Should unsupported telemetry attributes remain `unknown` at runtime or be sampled from
  a prior when promoting a persona into a complete benchmark definition?
- Which trajectories may be retained or shared under the telemetry data policy?
- What cost and time budget is acceptable for the 1,152-run benchmark?
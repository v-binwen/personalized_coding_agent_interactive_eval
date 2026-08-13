# Project Progress Summary

## Goal

This project builds a persona-conditioned user experience evaluation pipeline for code agents.

The goal is not to create a benchmark leaderboard. Instead, the goal is to evaluate how different code agents interact with different simulated users, where each simulated user has stable, persona-specific preferences.

The core evaluation question is:

```text
Even if a code agent solves the task correctly, did it create a satisfying experience for this specific type of user?
```

## Core Design

### Task

- Tasks come from existing coding task sources, primarily SWE-bench Verified.
- Tasks are independent from personas.
- A task provides the issue context, repository environment, and factual verifier.

### Persona

- Personas are loaded from the existing persona files in the repo.
- A persona is not tied to a specific task.
- The same task can be evaluated under many different user personas.

### Simulated User

- The simulated user uses the selected persona as its stable preference profile.
- The simulated user observes only human-visible information:
  - agent messages
  - agent progress summaries
  - final diff
  - final stated outcome
- The simulated user does not edit code.
- The simulated user does not run tests.
- The simulated user interjects during the interaction when the agent output creates uncertainty, misses a user-relevant concern, or needs clarification.

### Code Agent

- The code agent works on the actual task repository.
- The code agent produces code changes.
- The code agent interacts with the simulated user during the task.
- The same code-agent session is reused within a single task.

### Verifier

- The verifier checks factual task success using the task's original test or verifier setup.
- The verifier answers:

```text
Did the code solve the underlying issue?
```

### Persona-Conditioned Judge

- The judge is the same simulated user.
- After the interaction, the simulated user evaluates the whole experience from its persona-specific perspective.
- The judge produces:
  - satisfaction score
  - persona-conditioned rubric
  - reasons for the score
  - evidence from the trajectory
  - feedback on whether the agent matched the user's preferences

## Key Evaluation Separation

The pipeline explicitly separates:

```text
factual correctness
```

from:

```text
user experience satisfaction
```

A task can pass the factual verifier but still receive a lower user-experience score if the agent:

- fails to explain an important boundary case
- ignores the user's preference for caution or concision
- produces a confusing explanation
- does not mention a regression risk
- gives insufficient confidence about testing
- makes a technically correct change but does not address the user's main concern

## Current Pipeline

The current interaction and evaluation chain is:

```text
task + persona
→ simulated user opening message
→ code agent works on task
→ simulated user observes agent output and diff
→ simulated user interjects when appropriate
→ code agent completes
→ verifier checks factual success
→ same simulated user judges satisfaction
→ report is generated
```

## Current Implementation Status

The project currently supports:

- persona-conditioned simulated users
- code-agent interaction loop
- simulated-user interjections based on visible agent output and diff
- simulator-as-judge satisfaction evaluation
- persona-conditioned rubric generation
- consistent code-agent session reuse within the same task
- recording code-agent model metadata
- SWE-bench Verified raw task pool integration
- UX-gap-oriented task selection
- local lazy-validation strategy for candidate tasks

## SWE-bench Verified Integration

The full SWE-bench Verified raw task pool has been downloaded locally.

```text
500 tasks
```

Local path:

```text
src/harbor/swebench-verified-raw/swe-bench-verified
```

Selected raw verifier runs have been tested successfully, including:

- `django__django-11790`
- `pytest-dev__pytest-7490`
- `scikit-learn__scikit-learn-10844`

Running all 500 tasks locally is not practical on the current laptop because of Docker image size, memory usage, disk usage, and network instability.

The current local strategy is:

```text
download all raw tasks
→ statically rank all 500 tasks
→ choose a small candidate set
→ validate candidates lazily
→ convert validated cases into interaction tasks
```

## DeepSWE Integration

The upstream DeepSWE raw task pool has also been downloaded locally.

```text
113 tasks
```

Local path:

```text
src/harbor/deepswe-raw/tasks
```

DeepSWE is used as an advanced long-horizon task slice. It is not the main task pool because DeepSWE tasks are generally longer, more requirement-heavy, and more expensive to validate locally.

The current DeepSWE strategy is:

```text
download all raw DeepSWE tasks
→ statically rank all 113 tasks
→ choose a small candidate set
→ adapt selected raw cases for local Harbor compatibility
→ validate candidates lazily
→ convert passing cases into interaction tasks
```

The current strongest DeepSWE candidates are:

```text
httpx-multipart-response-parsing
fastapi-deprecation-response-headers
bandit-incremental-cache-control
fastapi-implicit-head-options
```

`langchain-request-coalescing` remains a high-value advanced case, but it is heavier and should not be the first DeepSWE case used for broad experiments.

## Task Selection Logic

The task selector has been redesigned to focus on user-experience evaluation value.

Oracle solution patch size is not used as a signal. This avoids solution-side bias.

The current scoring formula is:

```text
selection_score = feasibility_score + ux_gap_score
```

### Feasibility Score

This estimates whether a task is practical to adapt.

Useful signals include:

- repo family that is practical for local adaptation
- short or moderate issue text
- manageable verifier configuration

### UX-Gap Score

This estimates whether a task can show a gap between factual correctness and user satisfaction.

Useful signals include:

- visible output behavior
- rendering or formatting issues
- error message quality
- warning or deprecation clarity
- redirect or workflow continuity
- developer-tool friction
- misleading documentation or API behavior
- cases where the agent should explain edge cases or confidence

### Infra Risk Score

This estimates local execution risk.

It is used for local validation planning, not for rejecting research-worthy tasks.

Risk signals include:

- database-heavy setup
- network-heavy setup
- compiler-heavy setup
- performance-heavy tests
- large or fragile verifier environments

## Generated Materials

Current generated files:

```text
paper_material/swebench_verified_candidate_cases.md
paper_material/swebench_verified_candidate_cases.json
paper_material/swebench_verified_all_ranked_cases.csv
paper_material/swebench_verified_local_validation_plan.md
paper_material/deepswe_candidate_cases.md
paper_material/deepswe_candidate_cases.json
paper_material/deepswe_all_ranked_cases.csv
paper_material/deepswe_local_selection_plan.md
paper_material/important_prompts.md
```

## Promising Initial Tasks

A strong first diverse set is:

```text
django__django-11790
django__django-16612
django__django-16899
sympy__sympy-21930
pytest-dev__pytest-7571
pylint-dev__pylint-4661
```

These cover:

- form rendering details
- redirect and query-string workflow preservation
- error message quality
- LaTeX and math rendering correctness
- logging fixture isolation
- developer environment cleanliness

Additional useful candidates:

```text
sympy__sympy-20916
matplotlib__matplotlib-22719
sphinx-doc__sphinx-10323
```

These are especially useful for demonstrating output quality, warnings, and documentation rendering.

## Recommended Next Step

The next concrete step is to take the first six selected tasks, validate them one by one with the raw verifier, then adapt the passing cases into the interaction format.

For each adapted task, run:

```text
same task + multiple personas + same code agent
```

Then compare:

```text
verifier result
vs.
persona-conditioned satisfaction score
```

This comparison is the core evidence for why personalized user simulation is useful.

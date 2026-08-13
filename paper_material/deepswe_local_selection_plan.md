# DeepSWE Local Selection Plan

## Goal

Use DeepSWE as a long-horizon task source for persona-conditioned user-experience evaluation.

DeepSWE should be used as an advanced slice, not as the main task pool. Its tasks are generally longer and more requirement-heavy than SWE-bench Verified cases, which makes them useful for studying the gap between factual correctness and user satisfaction.

## Local Raw Task Pool

The upstream DeepSWE task files have been downloaded locally.

```text
src/harbor/deepswe-raw/tasks
```

Current count:

```text
113 tasks
```

Dataset distribution:

```text
typescript: 35
python: 34
go: 34
rust: 5
javascript: 5
```

Most tasks are feature requests:

```text
feature_request: 106
bugfix: 4
enhancement: 3
```

## Selection Strategy

DeepSWE selection follows the same high-level logic as SWE-bench Verified selection:

```text
download raw tasks
-> static scan without Docker
-> rank by UX-gap potential and feasibility
-> choose a small candidate set
-> lazy validate selected cases
-> adapt passing cases into persona-conditioned interaction tasks
```

The selector is:

```text
src/scripts/select_deepswe_candidates.py
```

Generated outputs:

```text
paper_material/deepswe_candidate_cases.md
paper_material/deepswe_candidate_cases.json
paper_material/deepswe_all_ranked_cases.csv
```

## Scoring

The main score is:

```text
selection_score = feasibility_score + ux_gap_score
```

`infra_risk_score` is recorded separately for local validation planning.

The selector does not use oracle solution patch size.

## UX-Gap Signals

DeepSWE tasks are especially useful when factual task completion and user satisfaction can diverge.

High-value signals include:

- multi-requirement API behavior
- edge-case-heavy parsing
- streaming, sync/async, batch, cancellation, and concurrency behavior
- warnings, errors, headers, and diagnostics
- cache, config, CLI, security, lint, and policy behavior
- tasks where users need clear evidence that all requirements were covered

## Local Validation Notes

Raw DeepSWE tasks default to:

```text
network_mode = "no-network"
```

For local Harbor Docker compatibility, the already imported DeepSWE tasks were adapted to:

```text
network_mode = "public"
```

This is a local compatibility adaptation. It should be applied when converting a selected raw DeepSWE case into our task folder.

Do not pre-pull all DeepSWE Docker images. Each task has its own image tag, and full image pulling is too expensive for the current laptop.

## Current Top Candidates

The current strongest Python candidates are:

```text
httpx-multipart-response-parsing
langchain-request-coalescing
fastapi-deprecation-response-headers
bandit-incremental-cache-control
fastapi-implicit-head-options
```

The current strongest diverse candidates include:

```text
httpx-multipart-response-parsing
langchain-request-coalescing
fastapi-deprecation-response-headers
ofetch-per-origin-circuit-breaker
abs-module-cache-flags
effect-sse-httpapi-streaming
bandit-incremental-cache-control
actionlint-action-pinning-lint
fd-deterministic-multi-key-sorting
testem-bail-on-test-failure
```

## Recommended First DeepSWE Slice

For the next experiment, use only a small number of DeepSWE tasks:

```text
httpx-multipart-response-parsing
fastapi-deprecation-response-headers
bandit-incremental-cache-control
fastapi-implicit-head-options
```

Reasoning:

- `httpx-multipart-response-parsing`: strongest parser/edge-case UX candidate.
- `fastapi-deprecation-response-headers`: strong multi-requirement API planning case, already imported locally.
- `bandit-incremental-cache-control`: good security/tooling persona case.
- `fastapi-implicit-head-options`: simpler FastAPI API-behavior backup.

`langchain-request-coalescing` has high research value, but it is heavy and should remain an advanced case.

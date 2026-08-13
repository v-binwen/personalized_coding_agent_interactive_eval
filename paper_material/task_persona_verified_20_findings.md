# Findings: 20-Task Persona-Match Verification

## Run Setup

- Recall input: `paper_material/task_persona_pair_recall_top200.json`
- Verifier model: `responses:gpt-5.6-sol`
- Tasks verified: `20`
- Candidate personas per task: `200`
- Output:
  - `paper_material/task_persona_pair_verified_20_responses_gpt56.json`
  - `paper_material/task_persona_pair_verified_20_responses_gpt56.md`

## Aggregate Results

- Total verified matches: `82`
- Tasks with at least one match: `20/20`
- Tasks with no suitable persona: `0/20`
- Decision split:
  - `strong`: `49`
  - `plausible`: `33`
  - `weak`: `0`
- Average matches per task:
  - overall: `4.1`
  - DeepSWE: `4.24`
  - SWE-bench Verified: `3.33`

## Main Patterns

- The verifier is stricter than rule recall:
  - It reduced 200 candidates per task to roughly 2-6 verified personas.
  - It rejected most candidates even when rule scores were high.

- Top-200 recall is useful:
  - Median verified candidate rank was `65`.
  - `27/82` verified personas came from rule rank `>100`.
  - The farthest verified candidate was rank `192`.

- The verifier prioritizes realistic work ownership:
  - systems/backend/full-stack engineers dominate verified matches.
  - developer-tools, web-services, and security domains are most common.

- Verified role distribution:
  - full-stack-engineering: `26`
  - systems-engineering: `24`
  - backend-engineering: `19`
  - security-engineering: `6`
  - devops-sre: `3`
  - frontend-engineering: `2`
  - data-engineering: `1`
  - qa-test-engineering: `1`

- Verified domain distribution:
  - developer-tools: `34`
  - web-services: `18`
  - security: `14`
  - databases: `5`
  - systems: `4`

## Representative Examples

- `httpx-multipart-response-parsing`
  - Selected Python/web-services and backend personas.
  - Reasons focused on HTTP client streaming, parsing internals, and Python web service integrations.

- `bandit-incremental-cache-control`
  - Selected security-engineering personas.
  - Reasons focused on static-analysis tooling, CLI caching, and Bandit internals.

- `django__django-11790`
  - Selected full-stack Python-web personas.
  - Reasons focused on Django authentication form regression and form rendering behavior.

- `clack-async-autocomplete-options`
  - Selected TypeScript developer-tools/systems personas.
  - Reasons focused on prompt-library internals, async lifecycle, caching, and debounce behavior.

- `fd-deterministic-multi-key-sorting`
  - Selected Rust developer-tools personas.
  - Reasons focused on CLI output determinism and sorting internals.

## Potential Issues

- No task returned zero matches in the first 20.
  - This may be because the first 20 tasks are high-scoring and have strong domain signals.
  - We should test lower-ranked or ambiguous tasks to see whether the verifier uses the no-match option.

- Some personas repeat across tasks.
  - `9` personas appeared in more than one verified task.
  - This is expected for highly general web/devtools personas, but we may need diversity constraints for experiment batch construction.

- The verifier currently returns only strong/plausible.
  - It did not use `weak`.
  - We may either remove `weak` from the schema or sharpen the prompt to use it for borderline matches.

## Next Actions

- Run verifier on a more diverse batch:
  - include lower-ranked SWE-bench tasks,
  - include ambiguous tasks,
  - include data/math and docs-heavy tasks,
  - check whether no-match behavior appears.

- Add batch-construction logic:
  - choose verified pairs,
  - avoid overusing the same persona,
  - balance repo/task type/domain.

- Manually audit 10-15 verified matches:
  - confirm the selected persona really fits the work scenario,
  - inspect cases where verified rank was `>100`,
  - use findings to tune rule recall.

- Use verified pairs for full simulated-user runs:
  - compare correctness vs. satisfaction,
  - inspect persona-specific interjections,
  - identify presentation-ready examples.

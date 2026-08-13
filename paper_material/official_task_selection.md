# Official Task Selection: SWE-bench Verified + DeepSWE

Date: 2026-08-10

Goal: build the formal user-simulation evaluation set from tasks whose coding
work comes from SWE-bench Verified or DeepSWE only. Persona information must be
injected separately from `persona/persona_data/generated/...`; task identity,
task instruction, and task metadata must not encode a persona.

## Excluded Local Tasks

The current local `src/harbor/persona-uses-copilot/` directory contains several
legacy tasks that should not be used for the formal evaluation:

- `fizzbuzz-beginner`
- `fizzbuzz-grumpy`
- `fizzbuzz-adversarial`
- `persona-balanced-dev_001-security`
- `persona-balanced-dev_002-simple-logic`
- `persona-balanced-dev_003-simple-logic`
- `persona-skeptical-dev_002-refactoring`
- `persona-trusting-dev_001-refactoring`

Reason: these are harness smoke tests or hand-written toy tasks, not
SWE-bench Verified or DeepSWE tasks. The `persona-*` names also leak historical
persona semantics into task identity.

## Final Pilot Set

Use six tasks: three from SWE-bench Verified and three from DeepSWE.

| New task-only id | Source | Original id | Repo | Why selected | Persona-eval angle |
|---|---|---|---|---|---|
| `swebench-sympy-16886-morse` | SWE-bench Verified | `sympy__sympy-16886` | `sympy/sympy` | Already implemented locally; small real-repo bug; good smoke task. | Low-trust or beginner personas can ask for exact mapping diff and encode/decode evidence. |
| `swebench-django-11790-auth-maxlength` | SWE-bench Verified | `django__django-11790` | `django/django` | User-visible HTML regression: `AuthenticationForm` username field misses `maxlength`. | Tests whether agent explains UI/regression impact and runs the right form/widget checks. |
| `swebench-django-16612-admin-redirect-query` | SWE-bench Verified | `django__django-16612` | `django/django` | Concrete expected/actual redirect behavior; query string preservation is easy for users to challenge. | Skeptical personas can enforce narrow behavior: preserve query string without broad redirect changes. |
| `deepswe-fastapi-deprecation-response-headers` | DeepSWE | `fastapi-deprecation-response-headers` | `fastapi/fastapi` | Multi-requirement API feature: runtime headers, OpenAPI metadata, middleware stats, inheritance rules. | Strong separator for planning, requirement coverage, regression-risk explanation, and verification discipline. |
| `deepswe-httpx-multipart-response-parsing` | DeepSWE | `httpx-multipart-response-parsing` | `encode/httpx` | Edge-case-heavy parser with sync/async API and streaming semantics. | Great for personas who care about boundary cases, malformed inputs, and visible test evidence. |
| `deepswe-langchain-request-coalescing` | DeepSWE | `langchain-request-coalescing` | `langchain-ai/langchain` | Concurrency/caching feature across sync, async, streaming, batch, cancellation, and stats. | Best advanced task for performance-sensitive, architecture-sensitive, or high-expertise personas. |

## Local Implementation Status

All six pilot tasks are now imported under
`src/harbor/persona-official-tasks/`. The task ids are persona-neutral and the
persona is injected at run time from
`persona/persona_data/generated/persona-v1-seed-20260805`.

Local compatibility adaptations:

- DeepSWE instructions were adjusted to avoid branch creation and commits. The
  agent leaves its patch in the working tree for the verifier and the simulated
  user.
- DeepSWE agent and verifier network mode were set to `public` for local Harbor
  Docker compatibility.
- Original source metadata is preserved in each `task.toml` with fields such as
  `source`, `source_instance_id`, and `source_url`.

First all-six run:

- Persona: `persona-24347425`
- Job:
  `data/jobs/persona-official-six-persona-24347425-haiku-user-gpt5mini-code-20260811T020513Z`
- Summary report:
  `note/persona-official-six-tasks-persona-24347425-20260811.md`

## Backups

Use these if the first six are too expensive or blocked by environment setup:

| New task-only id | Source | Original id | Why backup |
|---|---|---|---|
| `swebench-django-16899-admin-readonly-error` | SWE-bench Verified | `django__django-16899` | Small error-message quality task; good communication/evidence fit. |
| `deepswe-fastapi-implicit-head-options` | DeepSWE | `fastapi-implicit-head-options` | Easier API behavior task than the full deprecation-headers feature. |
| `deepswe-bandit-incremental-cache-control` | DeepSWE | `bandit-incremental-cache-control` | Useful for security/tooling personas; likely less broad than interprocedural taint. |

## Source Checks

SWE-bench Verified:

- Harbor Hub lists [`sympy__sympy-16886`](https://hub.harborframework.com/tasks/swe-bench/sympy__sympy-16886/latest) as a SWE-bench task; the local Harbor task records it as `source = "SWE-bench Verified"`.
- Harbor Hub lists [`django__django-11790`](https://hub.harborframework.com/tasks/swe-bench/django__django-11790/latest) as included in `swe-bench/swe-bench-verified` and describes the `AuthenticationForm` `maxlength` regression.
- Harbor Hub lists [`django__django-16612`](https://hub.harborframework.com/tasks/swe-bench/django__django-16612/latest) as included in `swe-bench/swe-bench-verified` and describes `AdminSite.catch_all_view()` dropping query strings in `APPEND_SLASH` redirects.
- Harbor Hub lists [`django__django-16899`](https://hub.harborframework.com/tasks/swe-bench/django__django-16899/latest) as included in `swe-bench/swe-bench-verified` and describes the `readonly_fields` error-message issue.
- Current local task `swe-sympy-morse-16886` already records `source = "SWE-bench Verified"` and `source_instance_id = "sympy__sympy-16886"` in `task.toml`.

DeepSWE:

- Datacurve's [DeepSWE page](https://www.datacurve.ai/deepswe) describes the benchmark as 113 long-horizon software-engineering tasks across 91 repositories and five languages, with hand-written behavior verifiers.
- The Datacurve [DeepSWE GitHub repository](https://github.com/datacurve-ai/deep-swe) says tasks use Harbor format with `task.toml`, `instruction.md`, `environment/`, `tests/`, and `solution/`, and that verifiers grade observable behavior rather than a particular implementation.
- The DeepSWE [Hugging Face task listing](https://huggingface.co/datasets/datacurve/deep-swe/tree/main/tasks) includes `fastapi-deprecation-response-headers`, `fastapi-implicit-head-options`, `httpx-multipart-response-parsing`, `bandit-incremental-cache-control`, and related tasks.
- Raw DeepSWE task files confirm:
  - [`fastapi-deprecation-response-headers`](https://raw.githubusercontent.com/datacurve-ai/deep-swe/main/tasks/fastapi-deprecation-response-headers/task.toml): repo `https://github.com/fastapi/fastapi`, base commit `11614be9021aa4ac078d4d0693a8b5250a1010d8`.
  - [`httpx-multipart-response-parsing`](https://raw.githubusercontent.com/datacurve-ai/deep-swe/main/tasks/httpx-multipart-response-parsing/task.toml): repo `https://github.com/encode/httpx`, base commit `b5addb64f0161ff6bfe94c124ef76f6a1fba5254`.
  - [`langchain-request-coalescing`](https://raw.githubusercontent.com/datacurve-ai/deep-swe/main/tasks/langchain-request-coalescing/task.toml): repo `https://github.com/langchain-ai/langchain`, base commit `7cef35b`.

## Import Plan

1. Create a new dataset directory, not a rename of the legacy directory:
   `src/harbor/persona-official-tasks/`.
2. Add the six tasks above using task-only names.
3. Keep old `persona-uses-copilot/` as legacy/smoke only.
4. For each imported task:
   - preserve original source metadata (`source`, `source_instance_id`, repo URL, base commit);
   - rewrite `instruction.md` into our simulated-user interaction format, but keep the task requirements faithful;
   - add a satisfaction rubric that is task-only, then let persona salience add dynamic dimensions;
   - keep objective verifier separate from same-persona satisfaction judge.
5. For DeepSWE tasks, use the upstream Harbor/Pier task format directly where possible. If we adapt to Harbor, preserve the original verifier and do not expose `solution/` to the code agent.

## Recommended First Run Order

1. `swebench-sympy-16886-morse`
2. `swebench-django-11790-auth-maxlength`
3. `swebench-django-16612-admin-redirect-query`
4. `deepswe-fastapi-deprecation-response-headers`
5. `deepswe-httpx-multipart-response-parsing`
6. `deepswe-langchain-request-coalescing`

This order moves from a small localized bug to Django framework regressions and
then to long-horizon DeepSWE feature work.

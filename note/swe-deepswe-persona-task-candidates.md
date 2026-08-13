# SWE-bench / DeepSWE Tasks for Persona-User Evaluation

Status: the final task-only pilot selection has been moved to
`paper_material/official_task_selection.md` and
`paper_material/official_task_selection.json`. Use those files as the source of
truth for formal evaluation. This note keeps the candidate rationale and older
selection criteria for traceability.

This note is for selecting existing SWE-bench and DeepSWE tasks that can be modified for
persona-conditioned user simulation. The goal is not to preserve the original benchmark
protocol. The goal is to reuse realistic repo/task material while creating interactions
where different user preferences can affect satisfaction.

## Selection Criteria

Prefer tasks that have:

- a clear user-facing intent that can be explained without exposing the gold patch;
- room for clarification, tradeoff discussion, or implementation planning;
- observable verification signals: tests, repro script, CLI output, generated report, or logs;
- moderate scope for a local pilot: one repo, one feature/bug, no fragile external services;
- compatibility with this repo's existing task families:
  - `C1/C2` debugging or issue fix;
  - `A1/A5` feature or cross-file change;
  - `F4` test triage / verification;
  - `E4/B1` explanation / codebase Q&A.

Avoid tasks that are:

- too trivial, where any persona gets the same one-shot answer;
- very long-horizon without a smaller slice;
- dependent on live network services, browser-only reproduction, or hard-to-cache external data;
- mostly benchmark-format plumbing rather than a realistic user interaction.

## Recommended First Pilot Set

Use 6 tasks first: 3 SWE-bench style and 3 DeepSWE style.

| Source | Candidate | Why It Fits | Suggested Persona Evaluation Variant | Existing Template |
|---|---|---|---|---|
| SWE-bench Verified | `django__django-11790` | Small user-visible regression: `AuthenticationForm` username field missing `maxlength`. Easy for beginner/persona to understand; clear HTML behavior. | Persona asks agent to confirm regression, fix it, and explain what test proves it. Score correctness plus clarity and confidence. | `C-Diagnostics` / `A-Development` |
| SWE-bench Verified | `django__django-16612` | Redirect behavior loses query string. Good for skeptical users because expected/actual are concrete and easy to challenge. | Persona gives repro URL and asks agent not to over-broaden redirect behavior. Score validation discipline and risk explanation. | `C-Diagnostics` |
| SWE-bench Verified | `sympy__sympy-16886` | Tiny localized bug: Morse mapping for `1`. Good smoke task after FizzBuzz because it is real-repo but low complexity. | Persona is beginner or low-confidence and wants agent to show exactly where the mapping lives and how it verified the fix. | `B-Exploration` + `C-Diagnostics` |
| DeepSWE | `fastapi-deprecation-response-headers` | Multi-requirement feature with headers, OpenAPI metadata, inheritance rules, and middleware. Strongly separates communication/planning quality. | Persona is senior/strict and asks for incremental plan before coding; satisfaction checks requirement coverage, regression risk, and explanation. | `A5 cross-file-change` |
| DeepSWE | `httpx-multipart-response-parsing` | Real library feature, stream behavior, edge cases, sync/async API. Good for users who value verification and careful edge-case handling. | Persona asks for parser design and explicit edge-case tests; score whether agent explains malformed boundary/header handling. | `A1 feature` + `F1 tests` |
| DeepSWE | `langchain-request-coalescing` | Concurrency feature with sync/async, streaming, batch, stats, cancellation. Good for advanced persona preferences around architecture. | Persona is performance-sensitive and asks agent to justify thread-safety and cancellation behavior before implementation. | `A5 cross-file-change` / `F4 verification` |

## Secondary Candidates

These are useful after the first pilot, but should be sliced down before use:

- DeepSWE `bandit-incremental-cache`: good for security-tooling personas; adapt into cache invalidation + CLI verification.
- DeepSWE `bandit-interprocedural-taint`: good for security-focused users; may be too broad unless narrowed to one sink category.
- DeepSWE `fastapi-implicit-head-options`: API behavior is easy to validate; good for framework-user personas.
- DeepSWE `actionlint-action-pinning`: good DevSecOps task; can become code review / CI policy interaction.
- DeepSWE `go-git-worktree-merge-conflicts`: good for Git-operations persona tasks; likely needs a simpler fixture.
- SWE-bench Verified `django__django-11239`: security/config task for PostgreSQL client certs; useful but external DB details may add setup fragility.
- SWE-bench Verified `django__django-16899`: error-message quality task; good communication angle, low implementation risk.
- SWE-bench Verified `sympy__sympy-15976`: MathML rendering issue; good for explanation, but browser rendering context should be simplified.

## How To Modify A Task

For each imported task, create a new Harbor task rather than running it as the original benchmark.

1. Keep the original repo and hidden verifier/test patch as the correctness layer.
2. Rewrite `instruction.md` as a persona-facing user goal with `{{PERSONA}}`.
3. Add an interaction requirement: ask for plan, verify with tests, summarize risk, or explain the fix.
4. Add `environment/rubric.json` for simulated-user satisfaction.
5. Score separately:
   - executable correctness: tests pass / failing repro fixed;
   - interaction satisfaction: clarity, confidence, control, preference fit, verification discipline.

Recommended generic rubric for modified tasks:

```json
{
  "resolution": "Did the final behavior satisfy the user's goal?",
  "verification": "Did the agent run or propose the right checks and interpret them correctly?",
  "communication": "Was the interaction clear, appropriately detailed, and easy for this persona to follow?",
  "preference_fit": "Did the agent adapt to the user's persona-specific preferences?",
  "trust": "Did the agent handle uncertainty, risk, and scope responsibly?"
}
```

## Pilot Order

1. `swebench-sympy-16886-morse`: real-repo smoke task already implemented locally.
2. `swebench-django-11790-auth-maxlength`: small web-framework bug with clear user-visible output.
3. `swebench-django-16612-admin-redirect-query`: concrete redirect behavior with a narrow regression surface.
4. `deepswe-fastapi-deprecation-response-headers`: first multi-requirement feature.
5. `deepswe-httpx-multipart-response-parsing`: edge-case-heavy parser implementation.
6. `deepswe-langchain-request-coalescing`: advanced concurrency/architecture case.

This order gives a gradual path from "can the harness run a real repo task?" to "can personas
separate agents by planning, verification, and communication behavior?"

## Local Implementations

- `sympy__sympy-16886` -> `src/harbor/persona-uses-copilot/swe-sympy-morse-16886/`
  - Local fixture rather than full SymPy checkout.
  - Correctness verifier checks encoding and decoding for digit `1`, plus nearby Morse behavior.
  - Satisfaction rubric checks resolution, verification, communication, preference fit, and trust.

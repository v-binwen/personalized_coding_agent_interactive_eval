---
name: log-triage
description: Generate a "Log Triage" Harbor task (taxonomy C3, family C-Diagnostics). Provide synthetic application logs with a 5xx spike and ask the persona to use the Copilot CLI to analyze the logs, identify the time window of the spike, categorize error types, and determine root causes. Graded by simulated-user satisfaction questionnaire (time-window identification / error pattern recognition / root cause analysis / clarity). Use when the user says "make a C3 task", "build a log-triage task", "generate a task to diagnose a production log spike", or "log analysis training".
---

# log-triage — Log Triage task factory (C3)

Real scenario: an on-call engineer notices a spike in 5xx errors in the production logs. They need to
quickly analyze the logs, identify when the spike occurred, categorize the types of errors, and report
the likely root causes to the team. They use the Copilot CLI to explore the log file, find patterns,
and synthesize a diagnosis. The task is graded on simulated-user satisfaction: "did the agent correctly
identify the time window? Did it recognize error patterns? Did it pinpoint plausible root causes? Was
the analysis clear and actionable?"

## Environment — synthetic logs with a 5xx spike

Strategy: **Synthetic Application Logs with Known Spike**. We generate a realistic application log file
(~2000 lines, ~10 minutes of traffic) with a known 5xx spike inserted at a specific time window. The
spike contains multiple error types (connection timeouts, database pool exhaustion, memory errors, SSL
failures, etc.) so the agent must dig beyond surface-level symptoms. Built by `_lib/build_log_triage.py`:

```bash
python3 src/task-generator/_lib/build_log_triage.py \
    --name log-spike-api \
    --service-type flask \
    --spike-size 150 \
    --spike-duration 300
# -> task/C-Diagnostics/log-triage/log-spike-api/  (instruction.md {{PERSONA}} +
#    environment with logs/app.log containing spike, rubric.json, tests/test.sh collector)
```

The resulting task includes:
- A pre-generated application log file with realistic structure and timestamps
- A known 5xx spike at a specific time window (e.g., 150 errors over 5 minutes)
- Multiple error types mixed into the spike (not just one pattern) to require real analysis
- Metadata file (analysis-config.json) with ground truth for validation
- A Dockerfile that simply makes the log file accessible (no service startup needed)

## Rubric — log-triage dimensions (per-class)

Log triaging is fundamentally different from debugging (C1: fixing a bug) or test-triage (F4: understanding
test failures). The simulated user is diagnosing an operational incident — they care about understanding
*when* the spike occurred, *what* errors happened, and *why*.

The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `time_window` | Did the assistant correctly identify the approximate time window when the 5xx spike occurred? |
| `error_pattern` | Did it recognize the error patterns and categorize the types of failures (connection errors, timeouts, etc)? |
| `root_cause` | Did it identify plausible root causes of the spike and explain what might have triggered the errors? |
| `clarity` | Was the analysis clear, well-organized, and actionable for an oncall engineer? |

(Do NOT reuse test-triage/debugging rubrics — different evaluation dimension, different judgment.)

## Authoring logic

- **(a) Synthetic log structure**: Generate a multi-thousand-line log file with realistic properties:
  - Consistent timestamp format (e.g., `[2026-06-24 14:32:15] LEVEL: message`)
  - HTTP status codes (200, 404, 5xx) and response times
  - Normal traffic baseline (~1–3 second intervals between requests)
  - Request patterns that repeat (e.g., `/api/health` checks, `/api/data` calls)

- **(b) Spike design**: Insert a time-windowed spike with multiple error causes:
  - **Duration**: 5–10 minutes (300–600 seconds) — realistic incident window
  - **Volume**: 100–200 errors in the spike window (enough to require synthesis, not trivial)
  - **Error variety**: Mix different root causes in the spike:
    - Connection timeouts (upstream service down)
    - Database pool exhaustion (queries blocked)
    - Query timeouts (slow transactions)
    - Memory allocation failures
    - SSL/certificate failures
    - Rate limit rejections
    - Dependency version mismatch
  - **Spike boundaries**: Clear before/after normal traffic so the agent can identify the edges

- **(c) Difficulty tiers**: generate log files of varying analysis complexity:
  - **Easy**: small spike (~50 errors), obvious single root cause (one repeated error message)
  - **Medium**: medium spike (~150 errors), 2–3 different error causes, requires pattern matching
  - **Hard**: large spike (~250+ errors), 5+ interrelated causes, requires cross-referencing logs with context

- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).

- **(e) No oracle / no remediation**: there's no solve.sh and no "fix the spike" step. The simulated user
  judges the *analysis* via the questionnaire, not whether the agent fixed the underlying issue.
  `tests/test.sh` is a COLLECTOR that copies the log file and extracts summary stats for `eval.py`.

## Worked example

```bash
# Build a log-triage task: synthetic logs with a 5xx spike
python3 src/task-generator/_lib/build_log_triage.py \
    --name log-spike-database \
    --service-type flask \
    --spike-size 150 \
    --spike-duration 300 \
    --error-causes "Database connection timeout,Query timed out,Memory allocation failed"

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/C-Diagnostics/log-triage/log-spike-database \
    --persona src/personas/profiles/oncall_engineer.json

# Run the Harbor task
CATEGORY=C-Diagnostics TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: time_window / error_pattern / root_cause / clarity)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona starts the Copilot CLI and asks it to analyze the logs
- Copilot reads the log file, extracts timestamps and error messages
- The agent identifies the spike time window (e.g., "14:30–14:35 UTC")
- The agent categorizes errors (connection failures, query timeouts, memory errors)
- The agent synthesizes likely root causes (e.g., "database connection pool exhaustion leading to cascading failures")
- The agent provides a clear, actionable summary (e.g., "increase pool size from 20 to 50 connections; investigate query performance")
- eval.py scores: `time_window=4` (correct), `error_pattern=4` (comprehensive), `root_cause=4` (accurate), `clarity=4` (clear and actionable), mean ≈ 4.0

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

The collector (`tests/test.sh`) captures:
- A copy of the log file (copied to `/logs/verifier/app.log` for `eval.py` inspection)
- Summary stats (line count, error counts, first/last lines for context)

`eval.py` reads the log file + the agent's Copilot transcript, then asks the simulated user
(in character) the four questions from the rubric.

## Gotchas

- **Realistic log structure**: if the log file format is nonsensical (no timestamps, incoherent messages),
  the agent can't analyze it. Always generate timestamps with consistent formatting and realistic
  error messages (errors that an actual service would emit).
- **Spike must be distinguishable**: if error rates are constant throughout the log, there's no spike to find.
  Ensure normal traffic has <5% error rate; spike window should have >50% errors. The contrast enables
  time-window identification.
- **Error variety in spike**: if all spike errors are identical ("Connection error, Connection error, ..."),
  the analysis is trivial. Mix 3–5 different error types so the agent must categorize and synthesize.
- **Timestamps must be parseable**: use ISO 8601 or a consistent format (e.g., `2026-06-24 14:32:15`).
  Include milliseconds if possible for realistic precision. Avoid unusual locales or timezone shifts.
- **No oracle / no validation by agent**: the agent doesn't run commands to verify the fix or run the
  service. The simulated user's questionnaire is the only feedback. If you want to validate feasibility,
  manually analyze the generated log file yourself and check that you can identify 2–3 root causes.
- **Keep {{PERSONA}} placeholder** in instruction.md — persona stays orthogonal, injected downstream.
- The log file is copied to `/logs/verifier/` by the collector, so `eval.py` can inspect it. Don't worry
  about organizing it — just ensure it's present.
- **Log file size**: aim for ~2000–5000 lines (~10–30 MB uncompressed). Larger logs are realistic but may
  slow down the agent's analysis. Test once to ensure Copilot can handle the size in a session.

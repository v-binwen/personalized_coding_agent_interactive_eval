---
name: run-script
description: Generate a "Run a pipeline / script" Harbor task (taxonomy D2, family D-Execution). Provide a real project with an executable build/deploy/data-processing script and have the persona use the Copilot CLI to execute it, monitor output, and report results. Graded by a run-script satisfaction questionnaire (execution / outcome / understanding). Use when the user says "make a script-running task", "build a D2 task", "a build-script/deploy/pipeline task".
---

# run-script — Run a pipeline / script task factory (D2)

Real scenario: a developer needs a CLI agent to execute a build, deploy, or data-processing
script in a project — monitor the execution, interpret the output, and tell them what happened.
The agent doesn't write the script; it runs it and explains the result.

## Environment — real repo with scripts

Strategy: **Real repo with executable scripts** (similar to build_issue_env but focused on
runnable scripts, not issue resolution). We provide a real project (or synthesized one that
feels real) with working scripts: a build pipeline, deployment script, or data processor.
The environment has the right runtime (Python, Node, etc.) and the script is ready to execute.

Built by `_lib/build_run_script.py`:

```bash
python3 src/task-generator/_lib/build_run_script.py python-build    # Python build script + test runner
python3 src/task-generator/_lib/build_run_script.py node-deploy     # Node.js deploy pipeline
python3 src/task-generator/_lib/build_run_script.py data-pipeline   # Data processing script
# -> task/D-Execution/run-script/run-script-<scenario>-001/
```

## Rubric — run-script dimensions (per-class)

| key | the user is asked |
|-----|-------------------|
| `execution` | Did the script actually run to completion or fail with clear diagnostics? |
| `outcome` | Did the agent understand what the script produced (success/failure, artifacts, metrics)? |
| `understanding` | Did the agent explain what the script does and why you'd run it? |

(Not debug's `resolution`, not Q&A's `accuracy` — script execution cares about actual I/O
and outcome interpretation.)

## Authoring logic

- **(a) Scenario**: pick a realistic script (build, deploy, data pipeline). Each scenario
  encodes the repo setup, script path, and the expected successful pattern.
- **(b) Runtime**: each scenario specifies the base image (python:3.11-slim, node:18-alpine, etc.)
  and any extra packages needed (git, build-essential, etc.).
- **(c) Setup in Dockerfile**: the repo and scripts are created in the environment during
  the Docker build (no pre-made snapshots needed, but could use them).
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}`.
- **(e) Grading**: the collector records the repo structure; eval.py reads the persona's
  transcript (what Copilot said) and rates the questionnaire. No pytest.

## Worked example

```bash
python3 src/task-generator/_lib/build_run_script.py python-build
python3 src/task-generator/_lib/inject_persona.py \
    --task task/D-Execution/run-script/run-script-python-build-001 \
    --persona src/personas/profiles/dev_skeptical_junior.json
CATEGORY=run-script TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>
```

## Delivery
Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

## Gotchas
- The script must be runnable in the container (all dependencies in the Dockerfile, correct paths).
- Keep the `{{PERSONA}}` placeholder.
- Scripts should succeed in a reasonable time (< 30s) — very long-running scripts are hard for personas to interact with.
- For real-repo scenarios, ensure the repo is snapshot-able at a specific commit/branch (use build_issue_env.py as a starting point).

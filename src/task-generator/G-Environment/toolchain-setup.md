---
name: toolchain-setup
description: Generate a "toolchain setup" Harbor task (taxonomy G4, family G-Environment). Pull a REAL repo with no linting/formatting/type-checking configuration, and the persona drives the Copilot CLI to SET UP tools (choose linter/formatter/type-checker, create configs, verify). Graded by a simulated-user satisfaction questionnaire (tool_selection / config_quality / verification). Use when the user says "make a toolchain task", "build a G4 task", or "a task where the agent sets up linting and formatting".
---

# toolchain-setup — Toolchain Setup (G4)

Real scenario: a developer has a Python project with solid code but no linting, formatting, or
type-checking setup. They want to configure a standard toolchain (linter, formatter, type-checker,
pre-commit hooks) so the team can maintain code quality. The agent **analyzes the repo, chooses
appropriate tools, creates config files, and verifies the toolchain works**.

This is distinct from G1 (install runtime deps) and G2 (fix a broken environment) — here the
focus is **setting up development tooling from scratch**, not fixing broken runtime state.

## Environment — real repo, toolchain configs removed

Strategy: **Real repo with toolchain stripped**. We snapshot a real GitHub repo and **deliberately
remove** any existing tool configurations (.ruff.toml, .pre-commit-config.yaml, etc.), leaving
only the project structure (pyproject.toml, source code). The agent must build the toolchain
config from scratch. Built by `_lib/build_toolchain_setup.py`:

```bash
python3 src/task-generator/_lib/build_toolchain_setup.py https://github.com/<owner>/<repo> \
    [--name <name>] [--ref main]
# -> task/G-Environment/toolchain-setup/<name>/  (instruction.md {{PERSONA}} + scenario,
#    repo snapshot [with toolchain configs removed], rubric.json, tests/test.sh collector)
```

## Rubric — toolchain-setup-specific dimensions (per-class)

A toolchain-setup task is judged on whether the agent chose SENSIBLE TOOLS, configured them
correctly, and VERIFIED they work — not whether it fixed a broken state or traced a flow.
The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `tool_selection` | Did the assistant choose appropriate linting/formatting tools for this project? |
| `config_quality` | Are the tool configurations correct, following best practices? |
| `verification` | Did it verify the toolchain works (lint/format runs, no errors)? |

(Do NOT reuse debug's `trust`, Q&A's `accuracy`, or env-setup's `diagnosis` — toolchain setup
asks about tool choices and their correctness, different questions.)

## Authoring logic

- **(a) Repo**: a real, well-structured Python project with a clear `pyproject.toml` or
  `setup.cfg` so the project structure is obvious.
- **(b) No existing toolchain**: all `.ruff.toml`, `.pre-commit-config.yaml`, `.flake8`, etc.
  are REMOVED by the builder, forcing the agent to build from scratch.
- **(c) Difficulty tiers**:
  - **easy** = small single-module project (agent just picks black + ruff + mypy and creates configs)
  - **medium** = multi-module project where the agent must choose tools that fit the structure
  - **hard** = project with unusual structure or implicit conventions the agent must discover
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No reference answer**: there's no solve.sh and no pytest — the simulated user judges
  tool choice + config quality + verification via the questionnaire.

## Worked example

```bash
# Build a task: psf/requests with toolchain stripped
python3 src/task-generator/_lib/build_toolchain_setup.py https://github.com/psf/requests \
    --name requests-toolchain

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/G-Environment/toolchain-setup/requests-toolchain \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=G-Environment TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: tool_selection/config_quality/verification)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona runs Copilot CLI to analyze the repo
- Copilot suggests tools (e.g., ruff for linting, black for formatting, mypy for type-checking)
- Copilot creates config files (.ruff.toml, .pre-commit-config.yaml, etc.)
- The persona verifies the toolchain works (runs the linter/formatter)
- eval.py scores: `tool_selection=5` (chose sensible tools), `config_quality=4` (configs are
  correct), `verification=5` (toolchain runs cleanly)

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the toolchain "correctness" is judged by the simulated user, not by a
test suite).

## Gotchas

- **Repo must have a project file** (pyproject.toml or setup.cfg). If it doesn't, the agent
  won't know what project it's working on. Use well-known Python projects.
- **Test the toolchain removal locally first**: after build_toolchain_setup.py runs, check that
  no `.ruff.toml`, `.pre-commit-config.yaml`, etc. remain. The builder's `clean_toolchain_configs`
  function handles this, but verify.
- **Repos must be installable**: the Dockerfile installs runtime deps, so pick repos where
  `pip install -e .` actually works. A broken repo will confound the toolchain-setup task.
- **Keep the `{{PERSONA}}` placeholder** in instruction.md — persona stays orthogonal.
- **The instruction describes WHAT tools to set up** (linting/formatting/type-checking), not HOW.
  The agent figures out the specific tool choice and configuration.

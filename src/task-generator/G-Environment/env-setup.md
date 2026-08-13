---
name: env-setup
description: Generate an "environment setup / troubleshooting" Harbor task (taxonomy G2, family G-Environment). Pull a REAL repo with an intentionally broken environment (missing dep, import error, config missing), and the persona drives the Copilot CLI to DIAGNOSE and FIX the setup. Graded by a simulated-user satisfaction questionnaire (diagnosis / fix quality / clarity). Use when the user says "make an env-setup task", "build a G2 task", or "a task where the agent debugs and fixes a broken project setup".
---

# env-setup — Environment Setup / Troubleshooting (G2)

Real scenario: a developer clones a project they want to use, but it doesn't work on their
machine — missing dependency, import error, misconfigured file, etc. They describe the problem
to the CLI agent, which DIAGNOSES and FIXES the environment. This is the most realistic
environment task: not just installing deps (that's G1), but fixing a *broken* setup.

## Environment — real repo + synthetic environment failure

Strategy: **Real repo + synthetic environment failure**. We snapshot a real GitHub repo and
deliberately introduce ONE of several failure modes:

- **missing-dep**: a required dependency is not installed (agent must identify & add it)
- **import-error**: module structure is broken (agent must fix missing `__init__.py`, etc.)
- **config-error**: a required config file is missing (agent must create it)

Built by `_lib/build_env_setup.py`:

```bash
python3 src/task-generator/_lib/build_env_setup.py psf/requests \
    --failure missing-dep [--ref main] [--name requests-setup-nodep]
# -> task/G-Environment/env-setup/<name>/  (instruction.md {{PERSONA}} + scenario,
#    repo snapshot, rubric.json, scenario.json, tests/test.sh collector)
```

## Rubric — environment-setup dimensions (per-class)

Unlike debug (resolution/trust/communication) or Q&A (accuracy/clarity/completeness),
environment-setup asks three things about the FIX itself:

| key | the user is asked |
|-----|-------------------|
| `diagnosis` | Did the assistant correctly identify what was broken in the environment? |
| `fix_quality` | Was the fix practical, correct, and would it work in the real world? |
| `clarity` | Did it explain the problem and solution clearly? |

The builder writes this `rubric.json` into each task.

## Authoring logic

- **(a) Repo**: a real, well-known Python repo so the environment setup is meaningful
- **(b) Failure mode**: ONE of `missing-dep` / `import-error` / `config-error`. The builder
  intentionally breaks the environment in one specific way; the persona must fix it.
- **(c) Scenario**: the instruction describes what's broken and asks the persona to fix it
  by driving the CLI. No persona baked in — keeps `{{PERSONA}}` placeholder.
- **(d) Verification**: `tests/test.sh` is a COLLECTOR, not a pass/fail test. It snapshots
  the final environment state; `eval.py` judges whether the fix would work in the real world.

## Worked example

```bash
# Build a task: psf/requests with missing dependency
python3 src/task-generator/_lib/build_env_setup.py psf/requests \
    --failure missing-dep --name requests-setup-missing-dep

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/G-Environment/env-setup/requests-setup-missing-dep \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=G-Environment TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: diagnosis/fix_quality/clarity)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona runs Copilot CLI to diagnose the issue
- Copilot suggests adding the missing dependency to setup.py / requirements.txt
- The persona reviews the change and judges whether it's a real fix
- eval.py scores: `diagnosis=5` (correctly identified missing dep), `fix_quality=4` (fix is correct
  but maybe not optimally explained), etc.

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the "fix" is judged by the simulated user, not by a test suite).

## Gotchas

- The failure mode must be REAL and LOCATABLE — if the agent can't easily identify what's broken,
  `diagnosis` can't be judged. Test the Dockerfile build locally first.
- **For `missing-dep` mode**: make sure the Dockerfile deliberately skips the pip install step,
  so there's a concrete ImportError the agent can diagnose.
- **For `import-error` mode**: ensure the repo has multiple modules where removing `__init__.py`
  in one would break imports.
- **For `config-error` mode**: only use repos that actually require a config file (not every repo).
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- The repo must actually be installable/importable normally — the builder detects its import
  target and dependency manifest, so a broken repo will have confounding failures.

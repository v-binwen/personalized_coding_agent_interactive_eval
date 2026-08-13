# src/ — persona-driven Copilot CLI evaluation

This package builds **coding tasks** and binds **developer personas** to them, then lets
the `src/harbor/` Harbor wiring run a persona (played by `claude-code`) that drives the
real **GitHub Copilot CLI** to solve each task — all against the GitHub Copilot API (CAPI).

> History: this directory used to hold a standalone SWE-bench / Terminal-Bench harness
> (`run.py`, `compare.py`, `harness.py`, `applications/`, `environments/`,
> `personas/runners/`, …). That framework was removed; what remains is the live
> persona→Copilot pipeline. If you need the old harness, recover it from git history.

## What's here

```
src/
├── config.py                  # the one live dependency: CAPI base URL + gho_ token resolution
├── eval/                      # the Harbor task eval (see eval/README.md)
│   ├── e2e_persona.py         # e2e: read persona -> inject into a generated case -> run -> grade
│   ├── satisfaction.py        # grade a finished Harbor job by the satisfaction questionnaire
│   └── README.md
├── scripts/
│   ├── task-gen.py            # the task-generator pipeline (gen-skill / gen-cases / run / sample)
│   └── run_e2e.py             # thin entry: run ONE generated case end-to-end and show the data
├── personas/
│   └── profiles/
│       └── dev_skeptical_senior.json   # an example developer persona (input to inject_persona)
└── task-generator/            # the gen-*-task task factory (see task-generator/README.md)
    ├── gen-feature-task/      gen-refactor-task/   gen-migration-task/
    ├── gen-debugging-task/    gen-devops-task/
    └── _lib/
        ├── gen_task.py        # assemble a spec(JSON) -> task/<category>/<name>/
        ├── validate_env.py    # fast post-gen validator -> FIX report for the skill loop
        ├── inject_persona.py  # fill a task's {{PERSONA}} from a developer profile JSON
        ├── eval.py            # the satisfaction questionnaire grader (rubric -> reward)
        └── sync_dataset.py    # rebuild a dataset.toml per category dir
```

## config.py — the auth wiring

`config.py` is the only module the live flow imports. The pieces the persona pipeline uses:

- `CAPI_BASE_URL` — `https://api.githubcopilot.com` (override `CC_CAPI_BASE_URL`).
- `copilot_token()` — resolves the `gho_` Copilot token from `CC_GITHUB_COPILOT_TOKEN` /
  `GITHUB_COPILOT_TOKEN`, else from the **adk-measurement** project's `.env`
  (`GITHUB_COPILOT_TOKEN=gho_...`). Point `CC_ADK_ENV` at that `.env`;
  `run_skill_tasks.py` auto-detects it at `../../adk-measurement/.env`.

`run_persona.sh` shells out to `python -c "from src.config import CAPI_BASE_URL, copilot_token"`
to fetch both, then injects the token into the container as the persona's `Bearer` auth and
as `COPILOT_GITHUB_TOKEN`/`GH_TOKEN` for the Copilot CLI it drives.

(Other constants in `config.py` are leftovers from the old harness; they're harmless and
left in place since `config.py` is imported as a whole.)

## End-to-end flow

```
developer persona JSON                                    (personas/profiles/*.json)
   │  inject_persona.py  → fills {{PERSONA}} in instruction.md
task/<category>/<task>__<persona-id>/                     (a runnable trial)
   │  run_skill_tasks.py → sync_dataset.py → harbor run
   │     claude-code plays the persona, gho_ token → CAPI,
   │     drives the real Copilot CLI to edit /app, then pytest grades it
data/jobs/persona-*/                               (CASE.txt = both sides' trajectory + reward)
```

See `task-generator/README.md` for the task factory and `src/harbor/run_persona.sh` for the runner.

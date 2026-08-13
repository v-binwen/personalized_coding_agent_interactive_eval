# src/harbor — the Harbor run engine (decoupled)

This is the run engine for the persona→Copilot-CLI evaluation: it drives Harbor, grades, and
renders the per-case viewer. It was **derived from `test-harbor/`** (the original sandbox /
template), but nothing reads the old test-harbor/ layout (now removed) — the engine is decoupled and all
outputs go to the structured `data/` dir.

Two runners, two test modes — same `src/harbor/` home, same `data/jobs/` output:

```
① CLI test — coding agent in a terminal
src/scripts/task-gen.py run          ← orchestrates the four pieces below
        ├─ run_persona.sh     wrap `harbor run` (--path <dataset> --jobs-dir data/jobs --agent claude-code)
        ├─ extract_cases.py   pull each trial's transcript out of the fresh job
        ├─ evaluate_jobs.py   roll up rewards across a job
        └─ viz_case.py        render data/jobs/<job>/case-viz.html  (the per-case viewer)

② GUI test — coding agent in a desktop (e.g. VSCode), via computer-use
run_gui.sh                           ← wrap the LATEST harbor's Computer-1 (CUA) agent on CAPI
        ├─ probe_capi_cua.py  one-shot check that CAPI still forwards computer-use (verified ✓)
        └─ gui-tasks/hello-gui  the engine's sample GUI task (Xvfb+xfce+chromium smoke)
```

Both write to `data/jobs/` (CLI jobs are `persona-*`, GUI jobs are `gui-*`).

## Where data goes

Everything a run produces lands under **`data/jobs/persona-<UTC>/`**:
`result.json` (reward + per-dimension questionnaire), the trial dir (transcript, verifier
artifacts), and `case-viz.html`. This is the one place to look for output — see `data/README.md`.

## The four files

| file | role |
|------|------|
| `run_persona.sh`    | thin `harbor run` wrapper: resolves the gho_ token via `src.config`, builds the dataset env, runs the agent (`claude-code` persona → Copilot CLI, or `oracle` for a no-CAPI smoke test), writes the job to `data/jobs/`. Knobs via env: `TASK_DIR`, `AGENT`, `WORKERS`, `COPILOT_MODEL`, `PERSONA` (include-task glob). |
| `extract_cases.py`  | pull the agent transcript out of a finished job (stdlib only, operates on the job dir) |
| `evaluate_jobs.py`  | aggregate rewards across a job's trials |
| `viz_case.py`       | render the per-case HTML viewer (`case-viz.html`) |

## test-harbor/ (removed)

The old `test-harbor/` sandbox has been removed. Its live pieces moved here: the scripts to
`src/harbor/`, the `persona-uses-copilot/` template dataset to `src/harbor/persona-uses-copilot/`,
and job outputs now land in `data/jobs/`. The legacy `generate_*` profile scripts (prose-injection
era) were dropped — persona injection is now the DB + system-prompt path.

## Run

The engine is invoked through the pipeline, not directly:

```bash
# ① CLI test — real run (persona drives Copilot CLI), one case
AGENT=claude-code CATEGORY=<Family>/<sub> TASK=<case> src/scripts/task-gen.py run
# no-CAPI smoke test of the CLI engine
AGENT=oracle CATEGORY=<Family>/<sub> TASK=<case> src/scripts/task-gen.py run

# ② GUI test — Computer-1 drives a desktop on CAPI (real model + local docker desktop)
bash src/harbor/run_gui.sh                       # opus-4.8 CUA agent, gui-tasks/hello-gui
MODEL=claude-haiku-4.5 bash src/harbor/run_gui.sh
AGENT=oracle bash src/harbor/run_gui.sh          # no-cost smoke test of the GUI engine
python3 src/harbor/probe_capi_cua.py             # just check CAPI still forwards computer-use
```

> ② needs the latest harbor (0.15.0 at `/home/jintao/harbor-latest`) and a local docker desktop.
> `hello-gui` is the engine's sample GUI task; a real "open VSCode, run copilot in its terminal"
> task is a future addition (the GUI engine is wired and verified at the oracle level today).

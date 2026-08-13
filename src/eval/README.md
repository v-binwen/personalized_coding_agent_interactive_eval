# src/eval — the Harbor task eval

**Evaluation standard = "is the user satisfied?"**

After the simulated user (the persona) has used the Copilot CLI on a task in Harbor, we ask them —
in character, as that user — to fill a short satisfaction questionnaire. That answer is the score.
There is no oracle and no "did the test pass": the persona's satisfaction **is** the reward, and it
comes only from a real run.

```
task ──persona drives Copilot CLI (run_persona.sh / task-gen.py run)──▶ Harbor job
                                                                          │
                                              src/eval/satisfaction.py ───┘
                                              persona fills questionnaire → reward (0–1)
```

## Two tools here

- **`e2e_persona.py`** — the full pipeline for ONE case: read a persona → inject it into a
  generated case (`{{PERSONA}}` → filled) → run the case through Harbor with the persona driving
  the real Copilot CLI → grade satisfaction → assert it clears a threshold. This is the thing you
  run to actually evaluate a generated Harbor case with a persona. The thin entry
  `src/scripts/run_e2e.py` calls it on one case and dumps the resulting data (reward + per-dimension
  questionnaire) for you to eyeball:

  ```bash
  python3 src/scripts/run_e2e.py                              # default case + persona, REAL run
  python3 src/scripts/run_e2e.py --task task/<cat>/<sub>/<case> --persona src/personas/profiles/<p>.json
  python3 src/scripts/run_e2e.py --dry-run                    # inject only (no Harbor, no CAPI cost)
  ```

- **`satisfaction.py`** — grade an ALREADY-FINISHED job (e.g. a whole `task-gen.py run` batch),
  rather than driving a fresh single run. Use it to (re-)score a job dir under `data/jobs/`.

> Generation-time **validation** of a task (the fast, deterministic pre-filter a skill iterates
> on before the real run) is a task-factory tool and lives with the factory:
> `src/task-generator/_lib/validate_env.py` (see `src/task-generator/README.md`). It is NOT the
> eval — it only removes cheap, certain failure modes; the score still comes from here.

## Run it

```bash
# grade the newest job under data/jobs/  (auto-resolves the gho_ token — no export needed)
python3 src/eval/satisfaction.py

# a specific job, a different judge model, or a no-CAPI dry-run
python3 src/eval/satisfaction.py data/jobs/persona-XXXX
python3 src/eval/satisfaction.py --model claude-haiku-4-5
python3 src/eval/satisfaction.py --dry-run        # list trials + rubric, no CAPI, no writes
```

Exits non-zero if any trial came back dissatisfied (reward < 0.6), so it can gate a larger run.

## What it is (and isn't)

`satisfaction.py` is a **thin entry point**. The questionnaire grading itself lives in
`src/task-generator/_lib/eval.py` (per-task `rubric.json` or a default 4-question rubric, scored
1–5 → reward 0–1, written back to `result.json` + `verifier/reward.txt`). This file does NOT
re-implement that — it only (1) resolves the token like the rest of the pipeline so the eval
starts on its own, and (2) defaults to the newest job. One grader, no drift.

# User Simulation Project Code Bundle

This bundle contains the project code needed to run task-persona matching and the existing user-simulation/evaluation pipeline on another machine.

## What Is Included

- `src/`: core runner, simulator/evaluator, task generator, visualization, and task-persona matching scripts.
- `persona/`: persona schema, README, and conflict-rule metadata.
- `persona_benchmark/`, `note/`, `paper_material/*.md`: project notes and paper-facing materials.
- Root docs: `README.md`, `LICENSE`, `SECURITY.md`, `SUPPORT.md`.

## What Is Not Included

Large generated or machine-local artifacts are intentionally excluded:

- Generated persona database:
  - expected path: `persona/persona_data/generated/persona-v1-seed-20260805/`
- SWE-bench Verified downloaded tasks:
  - expected path: `src/harbor/swebench-verified-raw/swe-bench-verified/`
- DeepSWE downloaded tasks:
  - expected path: `src/harbor/deepswe-raw/tasks/`
- Historical job outputs:
  - `data/jobs/`
- Docker/image validation outputs, caches, `__pycache__`, and large JSON/CSV/JSONL experiment outputs.

## Data To Add On The New Machine

Place or download data into these paths before running full matching:

```bash
persona/persona_data/generated/persona-v1-seed-20260805/
src/harbor/swebench-verified-raw/swe-bench-verified/
src/harbor/deepswe-raw/tasks/
```

The matching script can also point to another persona path with `--persona-db`.

## Smoke Test

After adding at least a small persona subset and SWE-bench task subset:

```bash
PYTHONPYCACHEPREFIX=/tmp/codex_pycache \
python3 src/scripts/select_task_persona_pairs.py \
  --sources swebench \
  --task-pool top \
  --top-swebench 20 \
  --top-k 50 \
  --max-personas 5000 \
  --assignment-score-window 20 \
  --out-prefix paper_material/task_persona_pair_recall_smoke
```

Expected check:

- `selected_persona_duplicate` should usually be `false` for all rows at this scale.
- `top_personas` preserves the raw recall list for auditing.
- `selected_persona` is the unique-assignment result used for the experiment.

## Recommended Full SWE-bench Verified Matching

For full SWE-bench Verified task-persona matching with unique persona assignment:

```bash
PYTHONPYCACHEPREFIX=/tmp/codex_pycache \
python3 src/scripts/select_task_persona_pairs.py \
  --sources swebench \
  --task-pool all \
  --top-k 200 \
  --max-personas 0 \
  --assignment-score-window 20 \
  --out-prefix paper_material/swebench_verified_task_persona_unique_top200
```

If duplicate fallback remains high, rerun only after increasing recall:

```bash
PYTHONPYCACHEPREFIX=/tmp/codex_pycache \
python3 src/scripts/select_task_persona_pairs.py \
  --sources swebench \
  --task-pool all \
  --top-k 500 \
  --max-personas 0 \
  --assignment-score-window 25 \
  --out-prefix paper_material/swebench_verified_task_persona_unique_top500
```

## Current Matching Design

- Experiment unit remains `one task + one matched persona`.
- Persona matching focuses on whether the persona would plausibly encounter/request/evaluate the task in normal work.
- A retained match must have compatible language experience plus explicit role, domain, or ecosystem overlap; tasks without a strong match are omitted.
- Interaction preferences such as testing, trust, explanation demand, and terminal verbosity are audit metadata and do not affect technical matching.
- Django tasks are split into forms/rendering, template/i18n, ORM/database, request/response, admin, auth/security, and config/tooling subdomains.
- Plain language tags are ignored in core overlap scoring.
- Unique assignment uses scarcity-first matching over near-best retained candidates instead of simply taking the same best persona repeatedly.

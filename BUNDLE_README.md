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

## Recommended Diverse 93-Pair Selection

To balance the task sources, cap repeated repositories and professional persona attributes,
and emit a separate diversity audit:

```bash
PYTHONPYCACHEPREFIX=/tmp/codex_pycache \
python3 src/scripts/select_task_persona_pairs.py \
  --sources swebench deepswe \
  --task-pool all \
  --target-pairs 93 \
  --source-quota deepswe=48 \
  --source-quota swebench=45 \
  --max-tasks-per-repo 2 \
  --top-k 500 \
  --max-personas 0 \
  --assignment-score-window 25 \
  --minimum-match-score 40 \
  --persona-diversity-weight 3 \
  --max-personas-per-role 15 \
  --max-personas-per-domain 15 \
  --max-personas-per-ecosystem 18 \
  --minimum-personas-per-seniority 8 \
  --counterfactual-attribute trust_in_agent \
  --counterfactual-attribute testing_preference \
  --out-prefix paper_material/task_persona_pair_diverse_93
```

This writes `.json`, `.csv`, `.md`, and `_diversity.json` outputs. The diversity audit
contains categorical distributions and entropy, pairwise task/persona distance,
match-score loss, cap fallbacks, quota violations, and optional technically matched
counterfactual persona candidates. `--target-pairs` is an upper bound: tasks below
`--minimum-match-score` are excluded rather than retained to fill the target count.

## Current Matching Design

- Experiment unit remains `one task + one matched persona`.
- Persona matching focuses on whether the persona would plausibly encounter/request/evaluate the task in normal work.
- A retained match must have compatible language experience plus explicit role, domain, or ecosystem overlap; tasks without a strong match are omitted.
- Interaction preferences such as testing, trust, explanation demand, and terminal verbosity are audit metadata and do not affect technical matching.
- Django tasks are split into forms/rendering, template/i18n, ORM/database, request/response, admin, auth/security, and config/tooling subdomains.
- Plain language tags are ignored in core overlap scoring.
- Unique assignment uses scarcity-first matching over near-best retained candidates instead of simply taking the same best persona repeatedly.
- Task selection balances configured sources and rewards repository, language, task-kind, category, and tag novelty.
- Persona selection optimizes role, domain, ecosystem, seniority, and interaction-preference diversity only inside the configured near-best technical-match window.

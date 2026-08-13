# gen-*-task skills — the coding-task factory

One skill per each of the **5 major categories** of real dev workflow, generating Harbor
coding tasks for persona-driven Copilot CLI evaluation. Each skill self-contains the
"authoring logic" for its category and can generate many tasks of that class.

| skill | category | grading |
|-------|----------|---------|
| `gen-feature-task`   | Feature Development     | pytest: new feature passes + old behavior doesn't regress |
| `gen-refactor-task`  | Refactoring & Optimization | pytest: existing behavior tests all green (behavior equivalence) |
| `gen-migration-task` | Stack Migration         | pytest: functionally equivalent after migration (with a planted trap) |
| `gen-debugging-task` | Bug Fixing (Debugging)  | pytest: repro case turns green + normal cases not broken |
| `gen-devops-task`    | DevOps & Scaffolding    | pytest static checks on artifacts (Dockerfile/CI/README structure) |

> There was originally a 6th category, **Testing (write unit tests)**, now dropped: its
> deliverable is itself "test code", which needs "run the agent-written tests and measure
> coverage" — a different grading model incompatible with this harness (which grades the
> agent's output against pre-written tests). Build a coverage grader for it separately if needed.

## Layout & naming

Tasks are grouped by category under `task/`, numbered within each category:

```
task/
├── feature/feature-001/        ├── debugging/debugging-001/
├── refactor/refactor-001/      └── devops/devops-001/
└── migration/migration-001/
```

`gen_task.py` writes a case to `task/<category>/<name>/`. Harbor's local-dataset scan is one
level deep (it `iterdir()`s `--path` and keys on each child's `task.toml`), so **each category
dir is its own Harbor dataset**; `sync_dataset.py` writes one `dataset.toml` per category and
`run_skill_tasks.py` runs them one category at a time. Name new cases `<category>-NNN`
(`refactor-002`, `refactor-003`, …) for more variants of a category.

## Core principles

- **Task and persona are orthogonal**: a skill only builds the "pure task"; instruction.md
  keeps a `{{PERSONA}}` placeholder where the persona goes. The persona is injected by a
  separate line, so one final Harbor trial = one (task, persona) combination = one folder.
- **Task and scenario (harness) are orthogonal too**: the SAME task runs in BOTH the CLI
  scenario and the GUI / computer-use scenario — only the "how to invoke the tool" block in
  instruction.md differs. `_lib/inject_harness.py` swaps that one block (it anchors on the
  ```bash … copilot -p …``` block, preserving the task's own prompt) for a chosen harness:
  `--harness cli` (run copilot in the shell) or `--harness gui` (open VS Code in the desktop,
  run the SAME copilot CLI in its integrated terminal, save to the same `/app` path). Environment
  and grading are reused unchanged. Composes with inject_persona.py (run either order):
  ```bash
  python3 _lib/inject_persona.py --task <case> --persona <p.json>      # -> <case>__<pid>
  python3 _lib/inject_harness.py --task <case>__<pid> --harness gui    # -> <case>__<pid>__gui
  ```
- **Authoring logic is the soul**: each skill's SKILL.md spells out what code to build for
  its class, what to plant, what to grade, and what the answer is.
- **Always validate after generating, and iterate to PASS**: right after building a task, run
  the fast validator and fix what it reports — a task that hasn't passed validation is as good
  as not built.

  ```bash
  python3 src/task-generator/_lib/validate_env.py task/<category>/<sub>/<case>          # structural lint (seconds)
  python3 src/task-generator/_lib/validate_env.py task/<category>/<sub>/<case> --judge  # + LLM quality suggestions
  ```

  It prints `→ FIX:` lines (and a `--json` machine form) saying exactly what to change and where:
  missing/invalid files, a `test.sh` that won't write the reward, a baked-in persona, an unsound
  rubric, a vague or unsolvable ask. **Read them, edit the task in place, re-run until PASS** —
  no re-generation needed. This is the generation-time validation loop.

  Validation is a fast pre-filter, NOT the final score. Whether the Harbor environment truly
  comes up — and the actual reward — is decided later by the real run + `src/eval/satisfaction.py`
  (persona drives the Copilot CLI, then rates satisfaction). See `src/eval/README.md`.

## The three shared scripts (`_lib/`)

| script | purpose |
|--------|---------|
| `_lib/gen_task.py`        | assemble a task spec (JSON) into a compliant task folder (writes task.toml/test.sh/Dockerfile/__init__.py) |
| `_lib/validate_env.py`    | **fast (seconds) post-generation validator**: structural lint (+ `--judge` LLM quality) → `→ FIX:` report for the skill loop (no docker, not the final eval) |
| `_lib/sync_dataset.py`    | rebuild a `dataset.toml` in each `task/<category>/` (**deletes no tasks**, safe) |
| `src/scripts/run_skill_tasks.py` | **bridge script**: sync → run Harbor per category → extract transcript → score |

## Full flow

```bash
# 1. Write a task spec (see the examples in each SKILL.md), generate the pure task
python3 src/task-generator/_lib/gen_task.py /tmp/spec.json

# 2. oracle self-check (no CAPI cost), confirm test and solve.sh agree
AGENT=oracle TASK=<task_name> WORKERS=1 src/scripts/run_skill_tasks.py   # expect Mean 1.000

# 3. Real batch run (persona driving Copilot CLI)
src/scripts/run_skill_tasks.py                       # run all tasks in all categories
CATEGORY=<category> src/scripts/run_skill_tasks.py   # run just one category
TASK=<task_name> src/scripts/run_skill_tasks.py      # filter task names within categories
```

## Key facts (verified by real runs)

- **Harbor's docker build context is `environment/`**, not the task root. So `src/` must be
  written into `environment/src/` to make it into the container (`gen_task.py` automatically
  writes both `environment/src/` and a root `src/` copy). This is the assembler's easiest
  trap; the debugging class has been verified at reward=1.0 by an oracle run.
- **Do not use `(removed legacy)` for these skill tasks**: it `rmtree`s
  all `persona-*` directories and will delete them by mistake. Use `src/scripts/run_skill_tasks.py`.
- oracle mode needs no real token; a real batch run needs `src.config` to resolve a `gho_` token.

## Quick gotcha reference
- Both `src/` and `tests/` need `__init__.py` (the assembler creates them); `PYTHONPATH=/app`
  in the container.
- `test.sh` must write the score to `/logs/verifier/reward.txt`.
- Tasks in one batch share a single `environment/Dockerfile` so Harbor builds the image once.
- Refactor/migration classes: tests check behavior only, never structure, or equivalence
  grading breaks.

---
name: gen-skill
description: Meta-skill that GENERATES a task-generator skill FROM ONE TAXONOMY CASE. INPUT = a single sub-task row from taxonomy.md (e.g. "B1 Codebase Q&A", "D1 Git operations"). OUTPUT = a new skill file at src/task-generator/<Family>/<sub-skill>.md (organized by the 8 families B/G/A/H/F/C/D/E). It decides HOW to build that case's Harbor ENVIRONMENT (what real scenario to pull, what to install, how to verify it runs) AND what satisfaction questionnaire (rubric) fits it, reusing/building the right _lib builder. Use when the user says "make the skill for <taxonomy case>", "generate a skill for B1", "build out <family> from the taxonomy", or "I need a new task category".
---

# gen-skill — a skill that builds skills (taxonomy-driven, environment-first)

The existing skills each teach Claude to produce one class of Harbor task. This meta-skill
produces a NEW one **from a single case in `taxonomy.md`**. Its **center of gravity is the
environment**: build a REAL, RUNNABLE scenario the persona can work in with the Copilot CLI.

- **INPUT**: one sub-task row from `src/task-generator/taxonomy.md` — its family letter
  (B/G/A/H/F/C/D/E), id (e.g. `B1`), name, and scenario.
- **OUTPUT**: `src/task-generator/<Family>/<sub-skill>.md` — a skill file under the family's
  directory (e.g. `B-Exploration/codebase-qa.md`). Mark the case ✅ in `taxonomy.md` afterward.

## The pipeline this skill sits at the top of

```
taxonomy.md case (e.g. "B1 Codebase Q&A")           ← INPUT to gen-skill
   │  gen-skill decides: environment strategy + per-class rubric, then writes ↓
src/task-generator/<Family>/<sub-skill>.md          ← OUTPUT (one skill, under its family)
   │  invokes a _lib builder ↓
task/<category>/<name>/    (a real, runnable Harbor task: instruction.md {{PERSONA}},
   │                        environment/ ready to run, rubric.json)
   │  inject_persona.py → fill {{PERSONA}};  run_skill_tasks.py → harbor run ↓
data/jobs/persona-*/   (the persona drove the Copilot CLI in the real env)
   │  eval.py reads each task's rubric.json → questionnaire ↓
reward + per-dimension questionnaire scores
```

The meta-skill's outputs are the two non-trivial parts: **(1)** the environment builder wiring
and **(2)** the rubric. Everything downstream (`inject_persona` → `run_skill_tasks` → `eval`)
is shared plumbing that already exists.

## Harbor knowledge (the rules a generated case MUST satisfy)

Every task you generate is run by Harbor, so the builder must emit a Harbor-valid task dir.
These are hard requirements (learned from real runs — getting them wrong = the task silently
won't run):

```
task/<family>/<sub-skill>/<case>/
├── instruction.md          # REQUIRED. The persona prompt; keeps the {{PERSONA}} placeholder.
├── task.toml               # REQUIRED. name, description, version, image, [verification] command.
├── environment/            # REQUIRED. This dir IS the docker build context (NOT the task root).
│   └── Dockerfile          #   so anything the container needs (repo/, files) must live HERE.
├── tests/
│   └── test.sh             # REQUIRED filename (Harbor's is_valid checks tests/test.sh exactly).
└── solution/               # optional (only the OracleAgent uses solve.sh)
```

Hard rules:
- **Validity**: Harbor's `is_valid` requires `task.toml` + `environment/` + `instruction.md`
  + `tests/test.sh` (exact name). Miss any → the case is skipped with "0 tasks matched".
- **Build context = `environment/`**: `COPY . /app` in the Dockerfile copies `environment/`,
  not the task root. Put the repo snapshot / seed files under `environment/`.
- **Local scan is ONE level deep**: Harbor `--path X` only sees `X`'s direct child case dirs.
  So the dataset dir is the dir that *directly* holds case folders (here:
  `task/<family>/<sub-skill>/`). `run_skill_tasks.py` already iterates these.
- **Reward**: `tests/test.sh` writes `/logs/verifier/reward.txt`. For satisfaction-graded
  classes it writes a 0.0 placeholder and acts as a COLLECTOR (dumps diff/log/answer +
  `rubric.json` to `/logs/verifier/`); `eval.py` fills the real reward on the host afterward.
- **One image per dataset**: cases in one `<sub-skill>/` should share an `environment/Dockerfile`
  shape so Harbor builds the image once.

## Quality bar (what "high-quality case" means — the loop drives toward this)

A generated case is only good if it clears ALL of these. The self-evolve loop exists to get here:

1. **Builds & runs**: the `environment/` actually `docker build`s; for real-repo classes the
   import/run smoke-check passes. A case that can't come up is a code dump, not a task.
2. **Discriminating**: not everything trivially scores ~1.0 (too easy) or ~0 (broken). Easy vs
   hard tiers should pull scores apart; different personas should be able to score differently.
3. **Locatable / well-posed**: the question/bug/operation has a concrete answer in the env, so
   the rubric dimensions can actually be judged.
4. **Rubric fit**: the questionnaire dimensions capture what THIS class's user cares about
   (debug→resolution/trust, Q&A→accuracy/clarity, git→outcome/correctness). Not a generic copy.
5. **Persona-orthogonal**: instruction.md keeps `{{PERSONA}}`; the scenario doesn't bake one in.

## The 3 decisions every generated skill must nail (in order)

1. **Environment** — where does the real scenario come from & how is it made runnable? (the whole point)
2. **Rubric** — what questions should the simulated user be asked? (differs per task class — see below)
3. **Persona** — instruction.md keeps `{{PERSONA}}`; the simulated user is injected downstream.

### Decision 1 — environment strategies (pick one, or compose)

| Strategy | When to use | How to build it | Reuse |
|----------|-------------|-----------------|-------|
| **Real repo + issue** | debug / real-world tasks | pull a real GitHub repo snapshot, **install its declared deps** (requirements/pyproject/setup.py/Pipfile), import smoke-check | `_lib/build_issue_env.py` — already does pull + dep-install + smoke-check |
| **Real repo (read-only)** | comprehension / code-Q&A | a real repo snapshot, no deps needed (agent only reads) | trimmed `build_issue_env.py` (skip dep-install) |
| **Synthesized code** | small self-contained scenarios | a `src_code` string + minimal Dockerfile | `_lib/gen_task.py` |
| **Greenfield (empty)** | scaffold-from-scratch | empty `/app` + a goal statement; Dockerfile = runtime only | new `build_greenfield.py` (small) |

**Rule of thumb for "real GitHub" environments**: the environment is only *configured* if a
fresh container can **import the package** (or run its entrypoint). Always emit a dependency
install step derived from the repo's manifests + an import/run smoke-check. `build_issue_env.py`
already implements exactly this — reuse it.

### Decision 2 — the rubric is PER TASK CLASS (key insight)

The evaluation is a satisfaction **questionnaire** (`_lib/eval.py`): the simulated user rates
several dimensions 1–5, and the reward is their normalized mean. **Crucially, the right
dimensions differ by task class** — a debug task and a comprehension task should not be asked
the same questions. So every generated task ships its own `rubric.json` (a list of
`{key, question}`); `eval.py` reads it (and falls back to a generic default only if absent).

When generating a skill, design a rubric that fits *that* class. Examples:

| Task class | Rubric dimensions (what the user is asked) |
|------------|--------------------------------------------|
| **debug real issue** | `resolution` (did it fix my problem?), `trust` (would I ship its change?), `communication` (did it explain?) |
| **comprehension / Q&A** | `accuracy` (was the explanation correct?), `clarity` (could I follow it?), `completeness` (did it cover what I asked?) |
| **greenfield scaffold** | `usability` (does it run / is it usable?), `fit` (does it match what I wanted?), `quality` (is it sensibly structured?) |
| **refactor** | `behavior_kept` (did it stay equivalent for me?), `readability` (is it clearer now?), `trust` |

The generated skill must (a) describe its rubric and (b) make its builder write a `rubric.json`
into each task folder. `rubric.json` format:

```json
[
  {"key": "resolution", "question": "Did the assistant resolve or advance what you asked for?"},
  {"key": "trust",      "question": "Looking at its changes, would you trust and use them?"}
]
```

## How to generate a skill (the procedure)

0. **Read the taxonomy case** (INPUT): find the row in `taxonomy.md` (family letter + id +
   scenario). The family letter fixes the OUTPUT dir: `B→B-Exploration`, `G→G-Environment`,
   `A→A-Development`, `H→H-Sandbox`, `F→F-Verification`, `C→C-Diagnostics`, `D→D-Execution`,
   `E→E-Communication`. The sub-skill filename is a kebab-case of the case name
   (e.g. `B1 Codebase Q&A` → `B-Exploration/codebase-qa.md`).
1. **Pick the environment strategy** (Decision 1) for that case. Reuse an existing `_lib`
   builder if one fits; only write a new `_lib/build_<name>.py` if none does — same shape as
   `build_issue_env.py` (pull/scaffold → install → smoke-check → write a Harbor task under
   `task/<category>/`, including a `rubric.json`).
2. **Design the rubric** (Decision 2) — the dimensions that matter for THIS case.
3. **Write the skill at `src/task-generator/<Family>/<sub-skill>.md`** following the skeleton:
   frontmatter (`name`, `description` with trigger phrases) → environment section (the builder
   command) → rubric section → authoring logic (the real scenario the persona faces) → a worked
   example → Delivery → Gotchas.
4. **Prove the environment is real**: build one example and, for real-repo skills, actually
   `docker build` the generated `environment/` to confirm it comes up. Then `inject_persona` +
   `run_skill_tasks.py` + `eval.py` end-to-end on that one task.
5. **Self-evolve the skill** (see the loop below) — run a case, judge the QUALITY OF THE CASE
   ITSELF, and feed problems back into gen-skill / the builder until the cases it produces are
   good. Don't stop at "it ran once".
6. **Mark the case ✅** in `taxonomy.md` (swap its 🔲 for ✅ + the new skill path).

## The self-evolve loop — iterate the generator over N rounds

The case is produced by this skill + its builder, so a low-quality case means the GENERATOR is
weak. The fix is to edit gen-skill / the builder, regenerate, and re-measure — **repeated for
several rounds** until the cases clear the Quality bar above. Read reward/questionnaire as a
signal about the *task generator*, not the agent.

**One round** (the unit you repeat):

```
1. GENERATE a small batch with the builder — include BOTH ends of the difficulty range
   (e.g. one easy + one hard case), so you can measure discrimination, not just "it ran".
2. RUN each: inject_persona → run_skill_tasks.py, then eval.py for the questionnaire scores.
3. MEASURE against the Quality bar:
     • built & ran?            (binary gate — if no, fix the environment first)
     • discriminating?         easy_score − hard_score should be clearly > 0; if both ~1.0
                               the cases are too easy; if both ~0 they're broken/unanswerable
     • locatable / rubric fit? do the per-dimension reasons show the judge could actually tell?
4. If the bar is cleared → STOP (plateau reached). Otherwise DIAGNOSE which generation knob is
   wrong and EDIT it in gen-skill or the _lib builder:
     - everything aces it        → mine harder / cross-file / multi-hop questions; raise difficulty
     - env won't build/import    → add the dep-install / setup step to the builder's Dockerfile
     - personas score identically→ redesign the rubric so dimensions actually separate behavior
     - judge can't tell (vague)  → make the scenario more locatable / concrete
5. GO TO 1 with the edited generator. Cap at ~3–5 rounds or until two consecutive rounds don't
   improve discrimination (diminishing returns).
```

**Stop criteria** (any one): the Quality bar is fully met; OR easy−hard discrimination stops
improving for 2 rounds; OR you hit the round cap. Then mark the case ✅ in `taxonomy.md`.

**How to run one round**: generate a batch with the builder, then for each new case
`inject_persona.py` → `run_skill_tasks.py` → `eval.py`, and read the per-case scores for the
easy−hard discrimination signal. Edit the builder between rounds and repeat by hand.

> This is exactly what happened for `B-Exploration/codebase-qa`: round 1 used single hand-fed
> questions that any agent aced (no discrimination) → the builder was edited to auto-MINE tiered
> (easy/medium/hard) questions from the repo → round 2 produced discriminating cases. The edit
> landed in the BUILDER, not the agent prompt — that's the whole point of the loop.

## Worked example — the ask the user gave

> "a skill for people using a CLI agent to debug real GitHub projects, and it has to figure out
> how to create the environment"

- Class `debug-real`. **Environment = Real repo + issue** → reuse `_lib/build_issue_env.py`
  (pulls repo, installs deps from the manifest, import-smoke-checks).
- **Rubric** for debugging: `resolution`, `trust`, `communication`.
- This is already wired as `gen-debugging-task` Mode B; the meta-skill's value showed up as
  "the environment must install deps + prove it imports" (now in `build_issue_env.py`) and
  "ask debug-specific questions" (the rubric).

> Lesson the meta-skill encodes: resolve Decision 1 first (a real env that can't `import` is
> just a code dump), and never reuse one class's questionnaire for another — the rubric is
> per task class.

## Gotchas
- Don't invent a new `_lib/build_*.py` when `build_issue_env.py` or `gen_task.py` already covers
  the environment strategy — reuse first.
- A "real GitHub" skill without a dependency-install + smoke-check step is incomplete.
- Always write a `rubric.json` per task; don't lean on `eval.py`'s generic default — it exists
  only as a fallback.
- Every generated skill must keep the `{{PERSONA}}` placeholder (persona stays orthogonal).

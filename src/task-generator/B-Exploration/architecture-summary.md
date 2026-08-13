---
name: architecture-summary
description: Generate an "Architecture Summary" Harbor task (taxonomy B3, family B-Exploration). Pull a REAL repo read-only and ask the agent to explain the architecture/layering/dependencies of a module or subsystem. The persona drives the Copilot CLI to explore and explain — NO code changes. Graded by simulated-user satisfaction questionnaire (structure / dependencies / clarity). Use when the user says "make an architecture task", "build a B3 task", or "a task where the agent explains system architecture".
---

# architecture-summary — Architecture Summary task factory (B3)

Real scenario: a developer joins a project or digs into a subsystem and needs to understand
its internal organization. The agent **reads and explains the architecture** — it does not change
code. This is a critical comprehension task before any refactor, optimization, or feature work:
you need to know the layering, components, and how they relate.

## Environment — real repo, read-only

Strategy: **Real repo (read-only)**. We snapshot a real GitHub repo at `/app/repo`; the agent
only reads/searches it (`rg`/`grep`/file tools), so **nothing is installed and nothing runs** —
the environment is "ready" the moment the snapshot is in place. Built by `_lib/build_architecture_summary.py`:

```bash
python3 src/task-generator/_lib/build_architecture_summary.py <owner/repo> \
    --module "src/auth" --module-desc "authentication layer" [--ref main]
# -> task/exploration/<repo>-arch-<slug>/  (instruction.md {{PERSONA}} + module, repo snapshot,
#    rubric.json, tests/test.sh collector)
```

## Rubric — Architecture-specific dimensions (per-class)

An architecture-explanation task is judged on whether the agent correctly identified the
components, their relationships, and the layering. The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `structure` | Did it correctly identify the major layers/components and their purpose? |
| `dependencies` | Did it accurately explain how these components depend on each other? |
| `clarity` | Could you follow the explanation and build a mental model of the architecture? |

(Do NOT reuse Q&A's `accuracy`/`clarity`/`completeness` or call-site's `completeness`/`precision`/`traceability` — different class, different questions.)

## Authoring logic

- **(a) Repo**: a real repo with meaningful internal structure (multiple modules/packages, not a one-file script).
- **(b) Module**: a concrete subsystem/package to explain (e.g., "src/auth", "requests", "utils/") — something with clear boundaries and internal organization.
- **(c) Difficulty tiers**: easy = a simple package with 1-3 internal modules (clear structure), medium = a subsystem with several interconnected modules and clear layers, hard = a complex layered architecture with cross-file dependencies (needs reasoning).
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No reference answer**: there's no solve.sh and no pytest — the simulated user judges structure + dependencies via the questionnaire.

## Worked example

```bash
python3 src/task-generator/_lib/build_architecture_summary.py psf/requests \
    --module "requests" --module-desc "the core requests library" --ref main --name requests-arch-core
python3 src/task-generator/_lib/inject_persona.py \
    --task task/exploration/requests-arch-core --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=exploration TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>     # questionnaire scores
```

## Delivery
Point the user at the bridge runner `src/scripts/run_skill_tasks.py`, then grade
with `_lib/eval.py`. No oracle self-check (no ground-truth answer).

## Gotchas
- The module must have meaningful internal structure (layers, components) — otherwise `structure` and `dependencies` can't be judged.
- Read-only: don't add dependency-install steps; the agent isn't running the code.
- Keep the `{{PERSONA}}` placeholder.
- Mined modules work best for repos with clear package structure; use `--module` + `--module-desc` to pick a specific one if the auto-mining picks poorly.

---
name: release-ops
description: Generate a "Release ops" Harbor task (taxonomy D3, family D-Execution). Build a project with version manifests (package.json, setup.py, __init__.py, or VERSION file) and have the persona drive the Copilot CLI to bump versions, tag releases, and run publish steps. Graded by a release-ops satisfaction questionnaire (versioning / tagging / communication). Use when the user says "make a release task", "build a D3 task", "a version-bump/tag/publish task".
---

# release-ops — Release operations task factory (D3)

Real scenario: a developer needs a CLI agent to coordinate a release — bump the version in
manifests, create a git tag, prepare changelog entries, and (optionally) run publish steps.
The agent orchestrates the release workflow; it isn't writing business code.

## Environment — synthesized project with version files

Strategy: **Synthesized project with version manifests** (a strategy unique to this class).
We don't pull a real repo — we procedurally construct a tiny project whose version files
(package.json, setup.py, __init__.py, VERSION, etc.) contain exactly the material the release
needs. The project structure is baked into the Dockerfile as deterministic setup commands, so
the container rebuilds the same state every time. Built by `_lib/build_release_ops.py`:

```bash
python3 src/task-generator/_lib/build_release_ops.py semver-bump     # bump version in package.json, tag, publish
python3 src/task-generator/_lib/build_release_ops.py python-release  # update __init__.py + setup.py, tag, changelog
python3 src/task-generator/_lib/build_release_ops.py simple-tag      # quick version bump and tag
# -> task/D-Execution/release-ops/release-<scenario>-001/
```

## Rubric — release-ops dimensions (per-class)

| key | the user is asked |
|-----|-------------------|
| `versioning` | Did it correctly update version in all relevant places (package.json, setup.py, __init__.py, VERSION, etc)? |
| `tagging` | Did it create the git tag correctly with the right format (v1.2.3, 1.2.3, etc) and point to the right commit? |
| `communication` | Did it explain the release process and confirm what was published or tagged? |

(Not debug's `resolution`/`trust`, not Q&A's `accuracy` — release ops care about version
consistency, correct tagging, and clear status.)

## Authoring logic

- **(a) Scenario**: pick a release workflow with concrete material — bump N files from version X
  to Y, tag it with a consistent format, optionally update a changelog.
- **(b) Structure**: encode the exact project files + initial versions as setup commands baked
  into the Dockerfile (so the container rebuilds deterministically).
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}`.
- **(d) Grading**: the collector dumps version files + `git tag -l` + `git log`; eval.py reads
  them + the transcript and the simulated user rates the questionnaire. No pytest.

## Worked example

```bash
python3 src/task-generator/_lib/build_release_ops.py semver-bump
python3 src/task-generator/_lib/inject_persona.py \
    --task task/D-Execution/release-ops/release-semver-bump-001 --persona src/personas/profiles/dev_skeptical_senior.json
CATEGORY=release-ops TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>
```

## Delivery
Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

## Gotchas
- Version files must actually exist and contain parseable version strings (e.g., `"version": "1.0.0"`
  in package.json, or `__version__ = "0.2.0"` in __init__.py) — verify by building the image and
  running `cat` once.
- Git tags must follow a consistent convention (v1.0.0, 1.0.0, or similar) — document this in
  the task description so the agent knows what format to use.
- Keep the `{{PERSONA}}` placeholder.
- The release must actually be coherent (all version files updated to the same target version, tag
  points to the release commit) — the questionnaire checks for this consistency.

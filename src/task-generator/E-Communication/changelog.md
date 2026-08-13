---
name: changelog
description: Generate a "Changelog" Harbor task (taxonomy E3, family E-Communication). Build a git repo with release history and multiple commits between two version tags, then have the persona use the Copilot CLI to write a clear, well-organized changelog entry. Graded by a changelog satisfaction questionnaire (completeness / clarity / organization). Use when the user says "make a changelog task", "build an E3 task", "a changelog-generation writing task".
---

# changelog — Changelog generation task factory (E3)

Real scenario: a developer needs the CLI agent to generate a professional changelog entry from git history.
The agent reads commits between release tags and writes a clear, organized summary suitable for a
release announcement or release notes. The agent works with the Copilot CLI to compose and refine the changelog.

## Environment — real git repo with commit history and release tags

Strategy: **Real git repo with commit history between release tags**. We build a minimal but realistic
repo with two release tags marking version boundaries, and multiple commits in between organized by
type (features, fixes, refactoring, docs, breaking changes). The commits between the tags are what
the persona reads and summarizes. The repo is deterministically rebuilt each time via Dockerfile setup
commands. Built by `_lib/build_changelog.py`:

```bash
python3 src/task-generator/_lib/build_changelog.py feature-additions    # new feature release
python3 src/task-generator/_lib/build_changelog.py bugfix-release       # maintenance release
python3 src/task-generator/_lib/build_changelog.py major-milestone      # major version bump
# -> task/E-Communication/changelog/changelog-<scenario>-001/
```

## Rubric — changelog dimensions (per-class)

| key | the user is asked |
|-----|-------------------|
| `completeness` | Does the changelog cover all significant changes between the releases (features, fixes, breaking changes)? |
| `clarity` | Is the changelog easy to read and understand what changed and why? |
| `organization` | Is the changelog well-organized (by category, type, impact level, or release order)? |

(Not debug's `resolution`/`trust`, not Q&A's `accuracy` — changelogs care about
summarization, readability, and completeness of the story between releases.)

## Authoring logic

- **(a) Scenario**: pick a realistic release scenario with material worth documenting — a feature
  release, maintenance release, or major version bump. Add scenarios by adding to `SCENARIOS`.
- **(b) Commit history**: encode the exact commits between release tags as setup commands, structured
  logically by change type (features, fixes, refactors, docs). Baked into the Dockerfile so it's
  reproducible. Make the commits realistic but digestible (enough to require good summarization, but
  not overwhelming).
- **(c) No persona baked in**: instruction.md keeps `{{PERSONA}}`.
- **(d) Grading**: the collector dumps the git log, diff stats, and commits; lets the persona save
  their changelog; eval.py reads the transcript and asks a human (in character as the user) whether
  the changelog is complete, clear, and well-organized. No pytest.

## Worked example

```bash
python3 src/task-generator/_lib/build_changelog.py feature-additions
python3 src/task-generator/_lib/inject_persona.py \
    --task task/E-Communication/changelog/changelog-feature-additions-001 --persona src/personas/profiles/dev_junior.json
CATEGORY=changelog TASK=<persona-id> src/scripts/run_skill_tasks.py
python3 src/task-generator/_lib/eval.py <job-dir>
```

## Delivery
Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.

## Gotchas
- The repo must have git tags marking version boundaries and realistic commits between them —
  verify by building the image and running `git log v<old>..v<new> --oneline` once.
- Keep the `{{PERSONA}}` placeholder.
- The commits should be organized logically (features, fixes, docs, etc.) so the persona can
  write a structured changelog, not just a dump of commit messages.
- Make sure the commit messages are descriptive enough that the persona can understand what changed
  without reading full diffs — conventional commits (feat:, fix:, docs:, BREAKING:) help.
- The persona should save their changelog to `/app/changelog.md` or paste it in the transcript
  for eval.py to pick up.
- For major versions with breaking changes, emphasize that these should be highlighted prominently
  in the changelog so users know they need to migrate.

# Persona Salience Implementation

Date: 2026-08-08

Goal: use the full persona without forcing every persona field into every task.

## What Changed

Added a shared deterministic salience layer:

- `src/personas/salience.py`

It takes:

- full `persona.json`
- task text and, for judging, interaction text

It returns the task-relevant persona traits, for example:

- `testing_preference=require-tests`
- `command_confirmation=confirm-each`
- `dependency_preference=minimal-deps`
- `documentation_preference=required`
- `performance_sensitivity=high`
- `repo_expertise=low`
- `seniority=entry-level`
- `emotion=anxious`

Each item includes:

- trait key and value
- source path in persona
- priority
- expected visible user behavior
- matching satisfaction rubric dimension

## Simulator

Updated:

- `src/harbor/user_enabled_copilot.py`

At run time, the simulator now reads `/app/persona.json`, extracts top task-salient traits, writes:

- `agent/persona-salience.json`
- `agent/persona-salience.txt`

and injects them into both opening and follow-up simulator prompts as:

`TASK-SALIENT PERSONA TRAITS FOR THIS CASE`

The full persona is still present. Salience only tells the simulator which parts should be most visible for this task.

## Judge

Updated:

- `src/task-generator/_lib/eval.py`

The satisfaction judge now sees:

`TASK-SALIENT PERSONA TRAITS TO APPLY`

Dynamic rubric generation also uses the same salience list and adds `source=persona_salience` dimensions when relevant. This makes rubric evolution task-conditioned instead of only based on a small hard-coded subset of persona fields.

## Viewer

Updated:

- `src/harbor/viz_case.py`

The Persona section now shows `Task-Salient Persona Traits` when available, before the full injected persona prompt.

## Why Morse Still Mostly Shows Trust/Tests/Command Aspects

The Morse task is a narrow debugging task. Its natural activation surface is:

- correctness evidence
- testing/verification
- diff visibility
- command permission
- explanation level
- repo/Python expertise

Other persona fields are still available, but they will become salient on other task families:

- docs/changelog tasks activate `documentation_preference`
- dependency/env setup tasks activate `dependency_preference` and `tool_permission`
- performance tasks activate `performance_sensitivity`
- external lookup tasks activate `openness`, source expectations, and domain background
- large cross-file tasks activate `repository_scale_experience`, `seniority`, and `scope_stability`

## Verification

Static compile passed:

`python3 -m py_compile src/personas/salience.py src/personas/__init__.py src/harbor/user_enabled_copilot.py src/task-generator/_lib/eval.py src/harbor/viz_case.py`

Dry-run judge rubric on an existing Morse case now includes multiple `source=persona_salience` dimensions.

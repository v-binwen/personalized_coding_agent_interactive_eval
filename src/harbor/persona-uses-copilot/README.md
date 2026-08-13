# persona-uses-copilot — a local Harbor dataset

A **dataset of tasks** for a simulated user to drive a coding agent. The persona is
selected independently at run time from `persona/persona_data/...` and injected as the
driver agent's system prompt. Task folders should describe only the work, verifier, and
rubric; they should not bake a specific personality into `instruction.md`.

> **persona != task.** The same task should be reusable across many personas, and the same
> persona should be reusable across many tasks.

## Task Members

| folder | task |
|---|---|
| `fizzbuzz-beginner/` | FizzBuzz command-line tool |
| `fizzbuzz-grumpy/` | legacy FizzBuzz persona-baked variant |
| `fizzbuzz-adversarial/` | legacy FizzBuzz persona-baked variant |
| `swe-sympy-morse-16886/` | SWE-bench-adapted SymPy Morse-code bug |

## Why this is one dataset, not three projects

```
persona-uses-copilot/            <- the task dataset directory (point Harbor's --path here)
├── dataset.toml                 <- manifest (DOCUMENTATION; not required to run locally)
├── swe-sympy-morse-16886/
│   ├── instruction.md           <- task instructions for the simulated user
│   ├── task.toml
│   ├── environment/
│   ├── tests/
│   └── solution/
└── fizzbuzz-beginner/           <- another task folder
```

Harbor discovers members by scanning subdirectories (`path.iterdir()` +
`TaskPaths.is_valid()`), so **no `dataset.toml` is needed to run locally** — it's
only for `harbor publish`. The persona is supplied through `PERSONA_DB` /
`PERSONA_ID` or `PERSONA_SEED`; the runner snapshots the selected persona into each
trial under `trial/task/persona.*` so satisfaction eval can use the same simulated user.

## Running

From the repo root, via the runner one level up:

```bash
# all task members:
python -m src.scripts.run_persona

# just one task:
PERSONA=swe-sympy-morse-16886 python -m src.scripts.run_persona

# smoke-test the harness with no CAPI cost (oracle writes the reference solution):
AGENT=oracle python -m src.scripts.run_persona

# run one task with one generated persona from the original persona data folder:
PERSONA=swe-sympy-morse-16886 \
PERSONA_DB=persona/persona_data/generated/persona-v1-seed-20260805 \
PERSONA_ID=persona-00012 \
PERSONA_SCENARIO=terminal \
python -m src.scripts.run_persona

# SWE-Together-style loop:
# simulated user observes real Copilot code-agent turns and injects follow-up
# messages into the same Copilot code-agent session.
# By default both simulator decisions and code-agent turns use Copilot CLI auto
# routing. Set USER_SIMULATOR_BACKEND=claude-code to keep the same loop/eval but
# generate simulator decisions through Claude Code + CAPI instead.
# The wrapper records each call's actual chosenModel in trajectory metadata and
# user-enabled-copilot.jsonl. Set USER_MODEL / REQUIRED_USER_MODEL only for
# explicit model experiments.
AGENT=user-enabled-copilot \
USER_SIMULATOR_BACKEND=claude-code \
USER_MODEL=claude-opus-4-8 \
PERSONA=swe-sympy-morse-16886 \
PERSONA_DB=persona/persona_data/generated/persona-v1-seed-20260805 \
PERSONA_ID=persona-00012 \
PERSONA_SCENARIO=terminal \
python -m src.scripts.run_persona
```

The legacy `AGENT=copilot-cli` path makes one outer Copilot agent decide how to
invoke another Copilot process. `AGENT=user-enabled-copilot` is closer to
SWE-Together: a wrapper owns the loop, the simulated user only writes/withholds
user messages, and the code agent is the real Copilot CLI session under test.
Its logs include:

- `agent/trajectory.json` — interleaved simulated-user and code-agent turns.
- `agent/user-enabled-copilot.jsonl` — wrapper decisions and raw parsed events.
- `agent/code-agent-turn-*.jsonl` — raw Copilot CLI streams for code-agent turns.
- `agent/user-simulator-*.jsonl` — raw Copilot CLI streams for simulator decisions.

All Copilot calls authenticate with the same gho_ token against the real GitHub
Copilot API (`api.githubcopilot.com`).

## Adding a new persona

Do not copy task folders just to add personas. Add/select personas from
`persona/persona_data/...` and run the same task with a different `PERSONA_ID` or
`PERSONA_SEED`.

## Adding or modifying a task

Create a new task folder with `instruction.md`, `task.toml`, `environment/`, `tests/`,
and optionally `solution/`. Keep `instruction.md` task-specific: what the user wants,
how to invoke the SUT, and how to verify. Persona behavior comes from `PERSONA_DB`, not
from copying task folders.

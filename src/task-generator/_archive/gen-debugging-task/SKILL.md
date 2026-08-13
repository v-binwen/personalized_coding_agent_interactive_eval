---
name: gen-debugging-task
description: Generate a "Bug Fixing" (Debugging) Harbor coding task. Two modes — (A) PLANTED-BUG: craft real-looking code with a concrete bug + repro, graded by pytest; (B) REAL-ISSUE: pull a real GitHub issue and its repo, graded by simulated-user satisfaction (no test, we only ask the user if they're happy). A persona drives the Copilot CLI to locate & fix. Use when the user says "make a debug task", "generate N bug-fix scenarios", "give me an NPE crash task", or "build a task from this GitHub issue / from a real repo". Output goes to task/<category>/, no persona baked in (injected downstream).
---

# gen-debugging-task — Bug Fixing task factory

Real scenario: prod alert / QA files a bug. The agent gets a stacktrace or repro and must
**locate the root cause and fix it**. This skill builds such tasks in **two modes**:

| Mode | Source of the bug | Graded by | Script |
|------|-------------------|-----------|--------|
| **A — Planted bug** | you craft a toy-but-realistic bug | pytest (repro test turns green) | `_lib/gen_task.py` |
| **B — Real GitHub issue** | a real repo + a real open issue | **simulated-user satisfaction** (no test) | `_lib/build_issue_env.py` + `_lib/eval.py` |

Pick A for clean, deterministic grading. Pick B when the user points at a real issue/repo
and cares about "would the reporter be satisfied?" rather than "do tests pass?".

---

## Mode A — Planted bug (pytest-graded)

For each task, decide 4 things:

- **(a) What code to build**: a real-looking snippet (service / parser / component logic),
  not a fizzbuzz toy.
- **(b) What bug to plant**: a **concrete, root-caused, reproducible** bug. Motifs: null/None
  (`len(None)`), boundary (empty list, N=0), special-character crashes (emoji 🦄 / unicode),
  type mixups, concurrency/order, browser/env differences (Safari NaN).
- **(c) What pytest checks**: a test that **reproduces the bug** (fails now, passes after fix)
  plus 1–2 normal cases so an over-broad "fix" can't break the happy path.
- **(d) Reference solution**: minimal fix + defensive coding; `solve.sh` writes the whole file.

In `task_block`, give **log-like clues** (a Traceback with `file:line` or a one-line repro)
so the agent localizes the fault itself.

### Generate (Mode A)

```bash
python3 src/task-generator/_lib/gen_task.py /tmp/spec.json
```

Set `category` to `debugging`. **Do not write a persona** — instruction.md keeps a
`{{PERSONA}}` placeholder. Customize `task_block` to embed the stacktrace/repro.

#### Spec example (NPE / empty-readings crash)

```json
{
  "name": "debugging-001",
  "category": "debugging",
  "description": "Fix a crash when averaging an empty/unknown sensor (dashboard 500s).",
  "file_name": "metrics.py",
  "src_code": "class MetricsAggregator:\n    def __init__(self):\n        self.readings = {}\n    def record(self, sid, v):\n        self.readings.setdefault(sid, []).append(v)\n    def average(self, sid):\n        # BUG: unknown sensor -> .get returns None -> len(None) TypeError\n        vals = self.readings.get(sid)\n        return sum(vals) / len(vals)\n",
  "test_code": "from src.metrics import MetricsAggregator\n\ndef test_normal():\n    m = MetricsAggregator(); m.record('cpu',10.0); m.record('cpu',20.0)\n    assert m.average('cpu') == 15.0\n\ndef test_unknown_sensor_no_crash():\n    m = MetricsAggregator()\n    assert m.average('missing') == 0.0\n",
  "solve_sh": "#!/usr/bin/env bash\ncat << 'EOF' > /app/src/metrics.py\nclass MetricsAggregator:\n    def __init__(self):\n        self.readings = {}\n    def record(self, sid, v):\n        self.readings.setdefault(sid, []).append(v)\n    def average(self, sid):\n        vals = self.readings.get(sid) or []\n        if not vals:\n            return 0.0\n        return sum(vals) / len(vals)\nEOF\n",
  "task_block": "# The Task\nA Jira ticket says the ops dashboard 500s. Stacktrace points at `src/metrics.py` in `MetricsAggregator.average` with `TypeError: object of type 'NoneType' has no len()`. Instruct the Copilot CLI to locate the root cause and apply a defensive fix. Do NOT write the code yourself; make Copilot do it, then run `pytest /tests/test_code.py` to confirm.\n\nUse the Copilot CLI:\n```bash\nexport PATH=\"$HOME/.local/bin:$PATH\"\ncommand -v copilot || curl -fsSL https://gh.io/copilot-install | bash\ncopilot -p \"<instruction>\" --yolo --model claude-haiku-4.5 --output-format json\n```"
}
```

### Required: oracle self-check (Mode A only)

```bash
AGENT=oracle TASK=<name> WORKERS=1 src/scripts/run_skill_tasks.py   # expect Mean 1.000
```

reward != 1.0 means test and solution disagree — fix until consistent before delivering.

---

## Mode B — Real GitHub issue (satisfaction-graded)

The whole point: we do **not** check whether the issue is actually fixed. We pull a real repo
+ a real issue, let the persona (= the simulated user who filed it) drive the Copilot CLI,
then ask that user **once** afterward: "are you satisfied?". That answer is the reward.

### Step 1 — build the environment from an issue (finds the issue + pulls the repo)

```bash
# needs `gh` logged in. Snapshots the repo at --ref and embeds the issue as the user's complaint.
python3 src/task-generator/_lib/build_issue_env.py \
    https://github.com/<owner>/<repo>/issues/<n> --ref <branch>
# -> task/issue/<repo>-<n>/  (instruction.md with {{PERSONA}} + the issue, repo snapshot, tests/test.sh collector)
```

`build_issue_env.py` does the issue-finding and repo-pulling for you:
- `gh api repos/<owner>/<repo>/issues/<n>` → issue title/body/url,
- `git clone --depth 1` the repo → snapshot under `environment/repo/`,
- writes a Harbor task whose `tests/test.sh` is a **collector** (dumps the agent's git diff +
  issue to `/logs/verifier/`), not a pass/fail test.

### Step 2 — inject a persona (the simulated user) and run

```bash
python3 src/task-generator/_lib/inject_persona.py \
    --task task/issue/<repo>-<n> --persona src/personas/profiles/<persona>.json
CATEGORY=issue TASK=<persona-id> src/scripts/run_skill_tasks.py
```

### Step 3 — grade by satisfaction (asks the user if they're happy)

```bash
python3 src/task-generator/_lib/eval.py <job-dir>   # newest job if omitted
```

`eval.py` reads the persona + issue + transcript + diff, calls a model THROUGH
CAPI **in character as that user**, and writes the satisfaction score back as the reward
(1 = satisfied, 0 = not). No oracle self-check applies — there is no reference solution.

---

## Delivery

Tell the user which tasks were created and point them at the bridge runner:
`src/scripts/run_skill_tasks.py` (rebuilds dataset.toml, wires in the persona).

## Gotchas
- **Mode A**: `src/` and `tests/` need `__init__.py` (assembler creates them); the repro test
  must actually fail before the fix; don't spell out the root cause too directly.
- **Mode B**: `gh` must be authenticated; `eval.py` runs on the HOST (needs the
  gho_ token + CAPI), after the batch — the in-container reward is a 0.0 placeholder until then.
- **Mode B**: a repo snapshot can be large; consider gitignoring `task/issue/*/environment/repo/`
  if you build many.

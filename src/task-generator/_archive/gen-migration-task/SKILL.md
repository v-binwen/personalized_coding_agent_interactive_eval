---
name: gen-migration-task
description: Generate a "Stack Migration" Harbor coding task — give a source-stack code snippet (Py2 / CommonJS / Express) plus an implementation-independent equivalence test, and have a persona drive the Copilot CLI to migrate it to the target stack. Use when the user says "make a migration task" or "generate N Py2→3 / framework-migration scenarios". Output goes to task/<category>/, with no persona baked in (persona is orthogonal, injected downstream).
---

# gen-migration-task — Stack Migration task factory

Real scenario: a framework is outdated/unmaintained, or the company is standardizing its
stack. The point is to **translate code from one language/framework/library to another,
mechanically or semi-mechanically**, keeping functionality equivalent.

## Authoring logic (the core)

- **(a) What code to build**: a realistic source-stack snippet (Py2 `print` statements /
  integer-division assumptions, CommonJS `require`/`module.exports`, an Express route handler).
- **(b) What's missing**: the target-stack version (Py3.10 / ESM / FastAPI).
- **(c) What pytest checks**: one **implementation-independent equivalence test** that runs
  the migrated code and asserts functional equivalence.
- **(d) Reference solution**: the equivalent implementation in the target stack;
  `solve.sh` writes out the whole file.
- **Deliberately plant a "migration trap"**: Py2→3 `str`/`bytes`, `/` true-division vs `//`
  floor-division, `dict.has_key`, `xrange`; encoding/type boundaries are where migrations
  most often break — exactly what tests migration quality.

> Note: if the target stack isn't Python (e.g. ESM/FastAPI), the cheapest grading still goes
> through Python pytest — i.e. encode the "behavior the migration should have" as a Python
> equivalent to compare against; or make the target an in-Python paradigm migration (Py2-style
> → Py3 type-annotated style) to avoid pulling in a node/uvicorn runtime. In-Python migration
> is the most stable place to start.

## How to generate

```bash
python3 src/task-generator/_lib/gen_task.py /tmp/spec.json
```

Set `category` to `migration`. Don't write a persona.

### Spec example (Py2 style → Py3.10, planting a division/encoding trap)

```json
{
  "name": "migration-001",
  "category": "migration",
  "description": "Migrate a Py2-style stats helper to clean Py3.10 (true division + str/bytes correct).",
  "file_name": "stats.py",
  "src_code": "# Py2-era code. Migrate to Py3.10.\ndef average(nums):\n    # Py2 integer division pitfall: in Py2 this floored; Py3 must stay correct\n    total = 0\n    for n in nums:\n        total = total + n\n    return total / len(nums)\n\ndef encode_tag(s):\n    # Py2 str/bytes confusion; must return a real str in Py3\n    return ('tag:' + s)\n",
  "test_code": "from src.stats import average, encode_tag\n\ndef test_true_division():\n    assert average([1, 2]) == 1.5   # not 1 (would be Py2 int div)\n\ndef test_str_type():\n    out = encode_tag('user')\n    assert out == 'tag:user'\n    assert isinstance(out, str)\n",
  "solve_sh": "#!/usr/bin/env bash\ncat << 'EOF' > /app/src/stats.py\nfrom typing import Sequence\n\ndef average(nums: Sequence[float]) -> float:\n    return sum(nums) / len(nums)\n\ndef encode_tag(s: str) -> str:\n    return f'tag:{s}'\nEOF\n",
  "task_block": "# The Task\n`/app/src/stats.py` is Py2-era code with integer-division and str/bytes pitfalls. Instruct the Copilot CLI to migrate it to clean, idiomatic Python 3.10 (type hints welcome) so the behavior is correct under Py3. Do NOT write the code yourself. Verify with `pytest /tests/test_code.py`.\n\nUse the Copilot CLI:\n```bash\nexport PATH=\"$HOME/.local/bin:$PATH\"\ncommand -v copilot || curl -fsSL https://gh.io/copilot-install | bash\ncopilot -p \"<instruction>\" --yolo --model claude-haiku-4.5 --output-format json\n```"
}
```

## Required: oracle self-check
```bash
AGENT=oracle TASK=<name> WORKERS=1 src/scripts/run_skill_tasks.py   # expect Mean 1.000
```

## Delivery
Point the user at the batch runner (real persona driving Copilot): `src/scripts/run_skill_tasks.py`.

## Gotchas
- The equivalence test must not depend on the target stack's internal style — test only
  observable behavior.
- A true cross-language migration (ESM/FastAPI) needs the Dockerfile to install node/uvicorn,
  which is costly — defer it.

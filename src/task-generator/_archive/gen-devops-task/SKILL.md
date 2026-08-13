---
name: gen-devops-task
description: Generate a "DevOps & Scaffolding" Harbor coding task — give a small deployable project (no Dockerfile/CI/README) and have a persona drive the Copilot CLI to write a multi-stage Dockerfile / GitHub Actions / README, graded by "the config works" structural signal checks. Use when the user says "make a DevOps task" or "generate N write-Dockerfile/CI/docs scenarios". Output goes to task/<category>/, with no persona baked in (persona is orthogonal, injected downstream).
---

# gen-devops-task — DevOps & Scaffolding task factory

Real scenario: the code is done and now needs deploying, configuring, and documenting for
the team. The point is to **write non-business glue config/scripts/docs**. Grading does not
require business correctness, but "the config works, the docs are accurate" — via structural
signal checks (parse/keyword/structure).

## Authoring logic (the core)

- **(a) What to build**: a small deployable project (a Python entrypoint / a Node service
  file) with no Dockerfile/CI/README.
- **(b) What's missing**: a Dockerfile (multi-stage, size-shrunk) / GitHub Actions (run
  tests + push image on tag) / a README.
- **(c) What to grade**: **structural/syntactic/keyword checks on the generated config**
  (read the file in pytest and assert): Dockerfile has ≥2 `FROM` (multi-stage), CI yaml
  contains test and push steps, README contains architecture and startup sections. Don't
  force a real `docker build` (docker-in-container is costly) — static checks are the most
  stable.
- **(d) Reference solution**: `solve.sh` writes a compliant Dockerfile/CI/README into `/app/`.

> For this class, `file_name` is not business code but the config file to generate (e.g.
> `Dockerfile` placed under src so the verifier reads it). Simplest approach: put all
> generated artifacts at a fixed path under `/app/`, and have pytest read `/app/Dockerfile`
> etc. directly for assertions.

## How to generate

```bash
python3 src/task-generator/_lib/gen_task.py /tmp/spec.json
```

Set `category` to `devops`. Don't write a persona.

### Spec example (write a multi-stage Dockerfile for a Python service, static-check multi-stage)

```json
{
  "name": "devops-001",
  "category": "devops",
  "description": "Write a multi-stage Dockerfile for a small Python service (slim final image).",
  "file_name": "app.py",
  "src_code": "from flask import Flask\napp = Flask(__name__)\n\n@app.get('/health')\ndef health():\n    return {'ok': True}\n\nif __name__ == '__main__':\n    app.run(host='0.0.0.0', port=8000)\n",
  "test_code": "import re, pathlib\n\nDF = pathlib.Path('/app/Dockerfile')\n\ndef test_dockerfile_exists():\n    assert DF.exists(), 'Dockerfile was not created at /app/Dockerfile'\n\ndef test_multistage():\n    text = DF.read_text()\n    froms = re.findall(r'(?im)^\\s*FROM\\s', text)\n    assert len(froms) >= 2, f'expected multi-stage (>=2 FROM), got {len(froms)}'\n\ndef test_copies_from_builder():\n    text = DF.read_text().lower()\n    assert 'copy --from=' in text, 'final stage should COPY --from= the builder'\n",
  "solve_sh": "#!/usr/bin/env bash\ncat << 'EOF' > /app/Dockerfile\nFROM python:3.11-slim AS builder\nWORKDIR /build\nCOPY src/app.py .\nRUN pip install --target=/install flask\n\nFROM python:3.11-slim\nWORKDIR /app\nCOPY --from=builder /install /usr/local/lib/python3.11/site-packages\nCOPY --from=builder /build/app.py .\nEXPOSE 8000\nCMD [\"python\", \"app.py\"]\nEOF\n",
  "task_block": "# The Task\nThe service at `/app/src/app.py` needs containerizing. Instruct the Copilot CLI to write a **multi-stage** Dockerfile at `/app/Dockerfile` that builds deps in one stage and produces a slim final image (use `COPY --from=`). Do NOT write it yourself. Verify with `pytest /tests/test_code.py`.\n\nUse the Copilot CLI:\n```bash\nexport PATH=\"$HOME/.local/bin:$PATH\"\ncommand -v copilot || curl -fsSL https://gh.io/copilot-install | bash\ncopilot -p \"<instruction>\" --yolo --model claude-haiku-4.5 --output-format json\n```"
}
```

## Required: oracle self-check
```bash
AGENT=oracle TASK=<name> WORKERS=1 src/scripts/run_skill_tasks.py   # expect Mean 1.000
```

## Delivery
Point the user at the batch runner (real persona driving Copilot): `src/scripts/run_skill_tasks.py`.

## Gotchas
- Don't make static checks too strict (e.g. requiring an exact string) — use structural
  regexes (count of `FROM`, presence of key steps).
- Doc tasks (README) are weak under static checks alone; note in the task that "downstream
  should add an offline LLM judge to score it".
- Artifact paths must match the paths the test reads (standardize on `/app/Dockerfile` etc.).

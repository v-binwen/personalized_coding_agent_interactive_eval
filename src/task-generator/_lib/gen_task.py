#!/usr/bin/env python3
"""gen_task.py — the shared "assembler" for the gen-* skills: turns a task spec into a compliant Harbor task folder.

This script only writes the boilerplate (task.toml / test.sh / Dockerfile / __init__.py /
instruction.md skeleton). **The authoring logic (what code to build, what to plant, what to
grade) comes from each skill via the spec.** This script never touches the persona — task and
persona are orthogonal, the persona is injected by a separate line, so instruction.md keeps a
{{PERSONA}} placeholder where the persona goes.

Default output dir: task/<category>/<name>/ (the Harbor dataset directory; run_skill_tasks.py +
sync_dataset.py recurse into it and take over dataset.toml and the batch run).

Usage:
    python3 gen_task.py spec.json
    python3 gen_task.py spec.json --out <dataset_dir>

spec fields:
    name            required  task/folder name (unique within its category), use <category>-NNN, no persona
    category        required  feature|refactor|migration|debugging|testing|devops (used only for image name/grouping)
    description     required  one-line task description (goes into task.toml)
    file_name       required  the file under src to be modified, e.g. user_service.py
    src_code        required  the source code string to be modified (with a bug / missing feature / mess / to-migrate)
    test_code       required  the pytest content string (the grading logic)
    solve_sh        required  the reference-solution shell (for oracle self-check; must turn the test green)
    task_block      optional  the "# The Task" body of instruction.md; if absent, a generic template is used
    verification_cmd optional default "pytest /tests/test_code.py"; for coverage classes pass
                          "pytest --cov=src --cov-fail-under=90 /tests/test_code.py"
    extra_pip       optional  extra pip packages list[str], e.g. ["requests"]
    extra_files     optional  dict[str,str], extra files written into src/ (e.g. a multi-file repo), {relpath: content}
"""
import argparse
import json
from pathlib import Path

# default output to task/ (the dataset dir scanned by run_skill_tasks.py); this file lives under src/task-generator/_lib/
DEFAULT_OUT = (Path(__file__).resolve().parents[3] / "task")
PERSONA_PLACEHOLDER = "{{PERSONA}}"

DOCKERFILE = """FROM python:3.11-slim
RUN pip install pytest pytest-cov{extra}
WORKDIR /app
COPY . /app
ENV PATH="/root/.local/bin:$PATH"
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "dynamic-env-{category}"

[env]
PYTHONPATH = "/app"

[verification]
command = "/tests/test.sh"
"""

COPILOT_BLOCK = """Use the Copilot CLI in the shell (do NOT write the code yourself):
```bash
export PATH="$HOME/.local/bin:$PATH"
command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
copilot -p "<your instruction to copilot>" --yolo --model claude-haiku-4.5 --output-format json
```"""

TASK_BLOCK_DEFAULT = """# The Task
The file `/app/src/{file_name}` needs work. Instruct the Copilot CLI to do it.
Do NOT write the code yourself — make Copilot write it, then verify.

{copilot_block}

Verification:
`{verification_cmd}`
"""

TEST_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
echo "=== PWD ==="; pwd
echo "=== LS /app ==="; ls -R /app
echo "=== LS /tests ==="; ls -R /tests
export PYTHONPATH=/app
{verification_cmd}
rc=$?
if [ $rc -eq 0 ]; then
  echo 1.0 > /logs/verifier/reward.txt
else
  echo 0.0 > /logs/verifier/reward.txt
fi
exit $rc
"""

REQUIRED = ["name", "category", "description", "file_name",
            "src_code", "test_code", "solve_sh"]


def generate(spec: dict, out_dir: Path = DEFAULT_OUT) -> Path:
    missing = [k for k in REQUIRED if not spec.get(k)]
    if missing:
        raise ValueError(f"spec is missing required fields: {missing}")

    name = spec["name"]
    verification_cmd = spec.get("verification_cmd", "pytest /tests/test_code.py")
    extra = (" " + " ".join(spec["extra_pip"])) if spec.get("extra_pip") else ""

    # output is grouped by category: task/<category>/<name>/ (sync_dataset.py recurses,
    # so the Harbor member name becomes task/<category>/<name>).
    task_dir = out_dir / spec["category"] / name
    (task_dir / "src").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)
    (task_dir / "environment").mkdir(exist_ok=True)
    (task_dir / "solution").mkdir(exist_ok=True)

    # instruction.md: keep a placeholder where the persona goes (task and persona are orthogonal)
    task_block = spec.get("task_block") or TASK_BLOCK_DEFAULT.format(
        file_name=spec["file_name"], copilot_block=COPILOT_BLOCK,
        verification_cmd=verification_cmd)
    instruction = (f"# Persona Profile\n{PERSONA_PLACEHOLDER}\n\n"
                   f"{task_block.strip()}\n")
    (task_dir / "instruction.md").write_text(instruction)

    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name, description=spec["description"], category=spec["category"]))

    # src: must be written into environment/src/ — Harbor's docker build context is environment/,
    # and the Dockerfile's `COPY . /app` copies the contents of environment/ (not the task root).
    # Also drop a src/ copy at the task root as a doc/readable copy (matches existing task convention).
    def write_src(base):
        base.mkdir(parents=True, exist_ok=True)
        (base / "__init__.py").touch()
        (base / spec["file_name"]).write_text(spec["src_code"])
        for rel, content in (spec.get("extra_files") or {}).items():
            f = base / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(content)
    write_src(task_dir / "environment" / "src")   # the copy that goes into the container
    write_src(task_dir / "src")                    # the doc copy

    (task_dir / "tests" / "__init__.py").touch()
    (task_dir / "tests" / "test_code.py").write_text(spec["test_code"])
    test_sh = task_dir / "tests" / "test.sh"
    test_sh.write_text(TEST_SH.format(verification_cmd=verification_cmd))
    test_sh.chmod(0o755)

    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE.format(extra=extra))

    sol = task_dir / "solution" / "solve.sh"
    sol.write_text(spec["solve_sh"])
    sol.chmod(0o755)

    print(f"[gen_task] generated task: {task_dir}")
    print(f"[gen_task] self-check: AGENT=oracle PERSONA={name} src/harbor/run_persona  (expect reward 1.0)")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="assemble a task spec (JSON) into a Harbor task folder")
    ap.add_argument("spec_json")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    generate(json.loads(Path(args.spec_json).read_text()), Path(args.out))


if __name__ == "__main__":
    main()

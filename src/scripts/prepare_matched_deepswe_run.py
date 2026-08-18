#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path


REPO_TOP = Path(__file__).resolve().parents[2]
DEFAULT_MATCHES = REPO_TOP / "paper_material/deepswe_persona_matching_full_20260813.json"
DEFAULT_RAW_ROOT = REPO_TOP / "src/harbor/deepswe-raw/tasks"
DEFAULT_TASK_ROOT = REPO_TOP / "src/harbor/persona-deepswe-matched-20260813"
DEFAULT_PLAN = REPO_TOP / "paper_material/deepswe_persona_run_plan_20260813.json"
DATASET_NAME = "persona-deepswe-matched-20260813"
ZERO_DIGEST = "sha256:" + "0" * 64
COPILOT_CLI_VERSION = "1.0.80"
CLAUDE_CODE_VERSION = "2.1.232"
HARNESS_RUNTIME_IMAGE = (
    f"persona-harness-runtime:copilot-{COPILOT_CLI_VERSION}-"
    f"claude-{CLAUDE_CODE_VERSION}"
)
HARNESS_DOCKER_MARKER = "# Begin preinstalled evaluation harness CLIs."
HARNESS_DOCKER_END_MARKER = "# End preinstalled evaluation harness CLIs."
LEGACY_CLAUDE_DOCKER_MARKER = "# Preinstall Claude Code for the simulated-user harness."


def local_images() -> set[str]:
    output = subprocess.check_output(
        ["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}"],
        text=True,
    )
    return set(output.splitlines())


def local_harness_image(task_id: str, source_image: str) -> str:
    slug = re.sub(r"[^a-z0-9_.-]+", "-", task_id.lower()).strip("-.")[:80]
    digest = hashlib.sha256(source_image.encode()).hexdigest()[:12]
    return f"persona-deepswe-harness:{slug}-{digest}"


def adapt_task_toml(
    text: str,
    task_id: str,
    task_name: str,
    docker_image: str,
) -> str:
    # Harbor already collects /logs/artifacts as a conventional artifact root.
    # Keeping the nested model.patch declaration produces an overlapping-source
    # warning and the broader directory wins.
    text = re.sub(
        r'(?m)^artifacts\s*=\s*\["/logs/artifacts/model\.patch"\]\s*\n',
        "",
        text,
        count=1,
    )
    text = re.sub(
        r'(?m)^(name\s*=\s*)"[^"]*"',
        rf'\1"{DATASET_NAME}/{task_name}"',
        text,
        count=1,
    )
    metadata = (
        f'source = "DeepSWE"\n'
        f'source_instance_id = "{task_id}"\n'
        f'source_url = "https://raw.githubusercontent.com/datacurve-ai/deep-swe/main/tasks/{task_id}/task.toml"\n'
    )
    if "source_instance_id" not in text:
        text = re.sub(
            rf'(?m)^(task_id\s*=\s*"{re.escape(task_id)}"\s*)$',
            rf"\1\n{metadata.rstrip()}",
            text,
            count=1,
        )
    text = text.replace('network_mode = "no-network"', 'network_mode = "public"')
    text, replacements = re.subn(
        r"git diff --binary ([0-9a-f]{7,40}) HEAD > /logs/artifacts/model\.patch",
        r"git add -A && git diff --cached --binary \1 > /logs/artifacts/model.patch",
        text,
        count=1,
    )
    if replacements != 1:
        raise ValueError(f"task {task_id} is missing the expected model.patch collect command")
    text, replacements = re.subn(
        r'(?m)^docker_image\s*=\s*"[^"]+"',
        f'docker_image = "{docker_image}"',
        text,
        count=1,
    )
    if replacements != 1:
        raise ValueError(f"task {task_id} is missing environment.docker_image")
    return text


def adapt_instruction(text: str) -> str:
    original = "IMPORTANT: Please work on this in a new branch from main and commit everything when you are done."
    replacement = (
        "Do not create a branch or commit changes. Leave the final patch visible in "
        "the working tree and summarize the verification evidence you produced."
    )
    if original not in text:
        raise ValueError("DeepSWE instruction is missing the expected branch/commit footer")
    return text.replace(original, replacement)


def adapt_dockerfile(source_image: str) -> str:
    lines = [
        f"ARG BASE_IMAGE={source_image}",
        f"FROM {HARNESS_RUNTIME_IMAGE} AS harness",
        "FROM ${BASE_IMAGE}",
        "",
        HARNESS_DOCKER_MARKER,
        "COPY --from=harness /usr/local/bin/copilot /usr/local/bin/copilot",
        "COPY --from=harness /root/.cache/copilot /root/.cache/copilot",
        "COPY --from=harness /root/.local/bin/claude /root/.local/bin/claude",
        "COPY --from=harness /root/.local/share/claude /root/.local/share/claude",
        'ENV PATH="/root/.local/bin:${PATH}" \\',
        '    COPILOT_AUTO_UPDATE="false" \\',
        '    DISABLE_AUTOUPDATER="1"',
        "RUN copilot --version && claude --version",
        HARNESS_DOCKER_END_MARKER,
        "",
    ]
    return "\n".join(lines)


def write_dataset(task_root: Path, task_names: list[str]) -> None:
    lines = [
        "# Matched DeepSWE tasks for persona-conditioned Copilot CLI evaluation.",
        'schema_version = "1.0"',
        "",
        "[dataset]",
        f'name = "{DATASET_NAME}"',
        'description = "Strong task-persona matches selected from DeepSWE."',
        "",
    ]
    for task_name in task_names:
        lines.extend(
            [
                "[[tasks]]",
                f'name = "{DATASET_NAME}/{task_name}"',
                f'digest = "{ZERO_DIGEST}"',
                "",
            ]
        )
    (task_root / "dataset.toml").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matches", type=Path, default=DEFAULT_MATCHES)
    parser.add_argument("--raw-root", type=Path, default=DEFAULT_RAW_ROOT)
    parser.add_argument("--task-root", type=Path, default=DEFAULT_TASK_ROOT)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    args = parser.parse_args()

    matches = json.loads(args.matches.read_text(encoding="utf-8"))
    pairs = list(matches.get("pairs") or [])
    cached = local_images()

    def pair_order(pair: dict) -> tuple[int, int, str]:
        raw_path = Path(pair["task"]["raw_path"])
        task_data = tomllib.loads((raw_path / "task.toml").read_text(encoding="utf-8"))
        image = task_data["environment"]["docker_image"]
        return (0 if image in cached else 1, -int(pair["selected_match_score"]), pair["task"]["task_id"])

    pairs.sort(key=pair_order)
    args.task_root.mkdir(parents=True, exist_ok=True)
    plan_tasks: list[dict] = []
    task_names: list[str] = []

    for pair in pairs:
        task = pair["task"]
        selected = pair["selected_persona"]
        task_id = task["task_id"]
        persona_id = selected["persona"]["persona_id"]
        task_name = f"deepswe-{task_id}"
        source = args.raw_root / task_id
        target = args.task_root / task_name
        if not source.is_dir():
            raise FileNotFoundError(source)
        raw_task_data = tomllib.loads(
            (source / "task.toml").read_text(encoding="utf-8")
        )
        source_image = raw_task_data["environment"]["docker_image"]
        docker_image = local_harness_image(task_id, source_image)
        shutil.copytree(source, target, dirs_exist_ok=True)

        task_toml = target / "task.toml"
        task_text = adapt_task_toml(
            task_toml.read_text(encoding="utf-8"),
            task_id,
            task_name,
            docker_image,
        )
        task_toml.write_text(task_text, encoding="utf-8")

        instruction = target / "instruction.md"
        instruction.write_text(
            adapt_instruction(instruction.read_text(encoding="utf-8")),
            encoding="utf-8",
        )
        dockerfile = target / "environment" / "Dockerfile"
        dockerfile.write_text(
            adapt_dockerfile(source_image),
            encoding="utf-8",
        )

        task_names.append(task_name)
        plan_tasks.append(
            {
                "task_name": f"{DATASET_NAME}/{task_name}",
                "task_path": str(target.relative_to(REPO_TOP)),
                "source_instance_id": task_id,
                "selected_persona_id": persona_id,
                "selected_match_score": pair["selected_match_score"],
                "match_reasons": selected.get("likelihood_reasons") or [],
                "source_docker_image": source_image,
                "source_docker_image_cached_at_plan_time": source_image in cached,
                "docker_image": docker_image,
                "docker_image_cached_at_plan_time": docker_image in cached,
            }
        )

    write_dataset(args.task_root, task_names)
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    args.plan.write_text(
        json.dumps(
            {
                "source_matches": str(args.matches.relative_to(REPO_TOP)),
                "task_root": str(args.task_root.relative_to(REPO_TOP)),
                "cached_images_first": True,
                "task_count": len(plan_tasks),
                "tasks": plan_tasks,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    cached_count = sum(bool(task["docker_image_cached_at_plan_time"]) for task in plan_tasks)
    print(f"prepared tasks: {len(plan_tasks)}")
    print(f"cached images first: {cached_count}")
    print(f"task root: {args.task_root.relative_to(REPO_TOP)}")
    print(f"run plan: {args.plan.relative_to(REPO_TOP)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

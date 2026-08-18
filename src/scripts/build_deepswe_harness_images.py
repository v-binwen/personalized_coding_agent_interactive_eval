#!/usr/bin/env python3
"""Prepare and build local DeepSWE images with both evaluation harness CLIs."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

REPO_TOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_TOP))

from src.scripts.prepare_matched_deepswe_run import (
    HARNESS_RUNTIME_IMAGE,
    adapt_dockerfile,
    local_harness_image,
)


DEFAULT_PLAN = REPO_TOP / "paper_material/deepswe_persona_run_plan_20260813.json"
RUNTIME_CONTEXT = REPO_TOP / "src/harbor/harness-runtime"
DEFAULT_PROGRESS = REPO_TOP / "paper_material/deepswe_harness_image_build_progress.json"
DEFAULT_LOG_DIR = REPO_TOP / "data/harness-image-build-logs"


def docker_bin() -> str:
    configured = os.environ.get("DOCKER_BIN")
    if configured:
        return configured
    windows = Path("/mnt/c/Program Files/Docker/Docker/resources/bin/docker.exe")
    if windows.is_file():
        return str(windows)
    found = shutil.which("docker")
    if not found:
        raise FileNotFoundError("docker CLI not found")
    return found


def docker_path(path: Path, binary: str) -> str:
    if not binary.lower().endswith(".exe"):
        return str(path)
    return subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()


def replace_docker_image(task_toml: Path, image: str) -> None:
    text = task_toml.read_text(encoding="utf-8")
    text, count = re.subn(
        r'(?m)^docker_image\s*=\s*"[^"]+"',
        f'docker_image = "{image}"',
        text,
        count=1,
    )
    if count != 1:
        raise ValueError(f"{task_toml} is missing environment.docker_image")
    task_toml.write_text(text, encoding="utf-8")


def write_progress(
    path: Path,
    total: int,
    rows: list[dict],
    lock: threading.Lock,
) -> None:
    with lock:
        ordered = sorted(rows, key=lambda row: row["index"])
        successes = sum(row["returncode"] == 0 for row in ordered)
        payload = {
            "runtime_image": HARNESS_RUNTIME_IMAGE,
            "total": total,
            "completed": len(ordered),
            "remaining": total - len(ordered),
            "success_count": successes,
            "success_rate": successes / len(ordered) if ordered else None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "images": ordered,
        }
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(path)
        print(
            f"[image-progress] {len(ordered)}/{total} "
            f"built={successes}/{len(ordered)}",
            flush=True,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--progress", type=Path, default=DEFAULT_PROGRESS)
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    parser.add_argument("--only-source-id", action="append", default=[])
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.concurrency <= 0:
        raise SystemExit("--concurrency must be positive")

    plan_path = args.plan if args.plan.is_absolute() else REPO_TOP / args.plan
    progress_path = (
        args.progress if args.progress.is_absolute() else REPO_TOP / args.progress
    )
    log_dir = args.log_dir if args.log_dir.is_absolute() else REPO_TOP / args.log_dir
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    tasks = list(plan.get("tasks") or [])
    if args.only_source_id:
        wanted = set(args.only_source_id)
        tasks = [
            task for task in tasks if task.get("source_instance_id") in wanted
        ]
    if args.limit:
        tasks = tasks[: args.limit]
    binary = docker_bin()
    log_dir.mkdir(parents=True, exist_ok=True)
    progress_path.parent.mkdir(parents=True, exist_ok=True)

    runtime_context = docker_path(RUNTIME_CONTEXT, binary)
    subprocess.run(
        [
            binary,
            "build",
            "--progress=plain",
            "-t",
            HARNESS_RUNTIME_IMAGE,
            runtime_context,
        ],
        check=True,
    )

    prepared: list[dict] = []
    for index, task in enumerate(tasks, 1):
        source_image = task.get("source_docker_image") or task["docker_image"]
        task_id = task["source_instance_id"]
        local_image = local_harness_image(task_id, source_image)
        task_path = Path(task["task_path"])
        if not task_path.is_absolute():
            task_path = REPO_TOP / task_path
        task_path = task_path.resolve(strict=True)
        replace_docker_image(task_path / "task.toml", local_image)
        (task_path / "environment" / "Dockerfile").write_text(
            adapt_dockerfile(source_image),
            encoding="utf-8",
        )
        task["source_docker_image"] = source_image
        task["docker_image"] = local_image
        prepared.append(
            {
                "index": index,
                "source_instance_id": task_id,
                "source_image": source_image,
                "local_image": local_image,
                "context": docker_path(task_path / "environment", binary),
            }
        )

    local_images = set(
        subprocess.check_output(
            [binary, "image", "ls", "--format", "{{.Repository}}:{{.Tag}}"],
            text=True,
        ).splitlines()
    )
    prepared.sort(key=lambda item: item["source_image"] not in local_images)

    plan_tmp = plan_path.with_suffix(plan_path.suffix + ".tmp")
    plan_tmp.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    plan_tmp.replace(plan_path)

    rows: list[dict] = []
    lock = threading.Lock()
    write_progress(progress_path, len(prepared), rows, lock)

    def build(item: dict) -> dict:
        log_path = log_dir / f"{item['index']:03d}-{item['source_instance_id']}.log"
        with log_path.open("w", encoding="utf-8") as log:
            proc = subprocess.run(
                [
                    binary,
                    "build",
                    "--progress=plain",
                    "-t",
                    item["local_image"],
                    item["context"],
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                text=True,
            )
        return {
            "index": item["index"],
            "source_instance_id": item["source_instance_id"],
            "source_image": item["source_image"],
            "local_image": item["local_image"],
            "returncode": proc.returncode,
            "log": str(log_path),
        }

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=args.concurrency
    ) as executor:
        futures = [executor.submit(build, item) for item in prepared]
        for future in concurrent.futures.as_completed(futures):
            rows.append(future.result())
            write_progress(progress_path, len(prepared), rows, lock)

    return 0 if all(row["returncode"] == 0 for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

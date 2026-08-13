#!/usr/bin/env python3

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any


SAMPLE_SIZE = 20
RANDOM_SEED = 20260711
SOURCE_DIR = Path(__file__).resolve().parent.parent / "exports"
OUTPUT_DIR = Path(__file__).resolve().parent
SOURCE_PATTERNS = {
    "copilot_cli_v0_telemetry": "copilot_cli_v0_telemetry_20k_*.jsonl",
    "copilot_cli_v0_restricted_telemetry": (
        "copilot_cli_v0_restricted_telemetry_20k_*.jsonl"
    ),
}

SAFE_STRING_FIELDS = {"kind", "site", "kafka_cluster", "kafka_topic", "type_url"}
IDENTIFIER_FIELDS = {"id", "session_id", "copilot_tracking_id", "model_call_id"}
DATETIME_FIELDS = {"timestamp", "created_at", "kafka_timestamp"}


def reservoir_sample(path: Path, size: int, randomizer: random.Random) -> list[dict[str, Any]]:
    sample: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as source:
        for index, line in enumerate(source):
            row = json.loads(line)
            if index < size:
                sample.append(row)
                continue
            replacement = randomizer.randint(0, index)
            if replacement < size:
                sample[replacement] = row
    return sample


def demo_identifier(field: str, value: Any, mappings: dict[str, dict[str, str]]) -> Any:
    if value in (None, ""):
        return value
    original = str(value)
    if original not in mappings[field]:
        mappings[field][original] = f"demo-{field.replace('_id', '')}-{len(mappings[field]) + 1:03d}"
    return mappings[field][original]


def redact_dynamic(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: redact_dynamic(child) for key, child in value.items()}
    if isinstance(value, list):
        return [redact_dynamic(child) for child in value]
    if isinstance(value, str):
        return "<redacted:string>"
    return value


def sanitize_row(
    row: dict[str, Any], mappings: dict[str, dict[str, str]]
) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for field, value in row.items():
        if field in IDENTIFIER_FIELDS:
            sanitized[field] = demo_identifier(field, value, mappings)
        elif field in DATETIME_FIELDS:
            sanitized[field] = "<redacted:datetime>"
        elif field in SAFE_STRING_FIELDS:
            sanitized[field] = value
        elif field in {"properties", "metrics", "features", "client"}:
            sanitized[field] = redact_dynamic(value)
        elif isinstance(value, str):
            sanitized[field] = "<redacted:string>"
        else:
            sanitized[field] = value
    return sanitized


def main() -> None:
    randomizer = random.Random(RANDOM_SEED)
    mappings: dict[str, dict[str, str]] = defaultdict(dict)

    for table_name, pattern in SOURCE_PATTERNS.items():
        matches = sorted(SOURCE_DIR.glob(pattern))
        if not matches:
            raise FileNotFoundError(f"No source export matched {pattern}")
        source_path = matches[-1]
        rows = reservoir_sample(source_path, SAMPLE_SIZE, randomizer)
        sanitized_rows = [sanitize_row(row, mappings) for row in rows]
        output_path = OUTPUT_DIR / f"{table_name}.sample.jsonl"
        with output_path.open("w", encoding="utf-8") as output:
            for row in sanitized_rows:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"Wrote {len(sanitized_rows)} sanitized rows to {output_path}")


if __name__ == "__main__":
    main()
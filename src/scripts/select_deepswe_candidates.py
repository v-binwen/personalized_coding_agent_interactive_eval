#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - compatibility for Python < 3.11
    tomllib = None


ROOT = Path("src/harbor/deepswe-raw/tasks")
OUT_JSON = Path("paper_material/deepswe_candidate_cases.json")
OUT_MD = Path("paper_material/deepswe_candidate_cases.md")
OUT_CSV = Path("paper_material/deepswe_all_ranked_cases.csv")

LANGUAGE_FEASIBILITY_PRIOR = {
    "python": 16,
    "typescript": 10,
    "javascript": 10,
    "go": 7,
    "rust": 5,
}

CATEGORY_FEASIBILITY_PRIOR = {
    "bugfix": 8,
    "enhancement": 6,
    "feature_request": 4,
}

ALREADY_IMPORTED = {
    "fastapi-deprecation-response-headers",
    "httpx-multipart-response-parsing",
    "langchain-request-coalescing",
}

KNOWN_HIGH_SIGNAL_REPOS = {
    "fastapi/fastapi": 5,
    "encode/httpx": 5,
    "langchain-ai/langchain": 4,
    "PyCQA/bandit": 4,
    "PyCQA/bandit.git": 4,
    "pytest-dev/pytest": 4,
    "pallets/flask": 3,
}

UX_GAP_TERMS = {
    "error message": 12,
    "warning": 9,
    "deprecation": 9,
    "deprecated": 8,
    "header": 7,
    "headers": 7,
    "response": 5,
    "request": 5,
    "api": 6,
    "cli": 7,
    "config": 6,
    "cache": 7,
    "caching": 7,
    "coalescing": 9,
    "concurrent": 8,
    "concurrency": 8,
    "async": 7,
    "sync": 5,
    "stream": 8,
    "streaming": 8,
    "batch": 6,
    "cancellation": 8,
    "stats": 6,
    "security": 8,
    "taint": 8,
    "lint": 7,
    "format": 7,
    "formatting": 7,
    "render": 7,
    "schema": 7,
    "serialization": 7,
    "parsing": 7,
    "parser": 7,
    "multipart": 9,
    "deterministic": 7,
    "sorting": 6,
    "pagination": 7,
    "cursor": 7,
    "validation": 7,
    "invalid": 6,
    "malformed": 7,
    "edge": 5,
    "fallback": 6,
    "retry": 6,
    "audit": 6,
    "policy": 7,
    "permission": 6,
    "focus": 5,
    "accessibility": 7,
    "backward compatibility": 9,
    "no longer": 6,
    "preserve": 5,
    "misleading": 9,
    "confusing": 9,
    "incorrect": 7,
    "wrong": 7,
    "expected": 5,
}

INFRA_RISK_TERMS = {
    "database": 5,
    "postgres": 9,
    "mysql": 9,
    "redis": 8,
    "network": 6,
    "server": 4,
    "browser": 5,
    "kubernetes": 8,
    "docker": 7,
    "compiler": 6,
    "cython": 6,
    "memory": 5,
    "performance": 5,
    "benchmark": 5,
    "thread": 5,
    "threading": 5,
    "multiprocessing": 6,
    "concurrent": 4,
    "concurrency": 4,
    "race": 5,
    "go routine": 5,
    "goroutine": 5,
}

STEM_SIGNAL_TERMS = {
    "api",
    "async",
    "audit",
    "batch",
    "cache",
    "caching",
    "cli",
    "coalescing",
    "concurrent",
    "concurrency",
    "config",
    "cursor",
    "deprecated",
    "deprecation",
    "deterministic",
    "fallback",
    "format",
    "formatting",
    "header",
    "headers",
    "invalid",
    "lint",
    "malformed",
    "multipart",
    "pagination",
    "parser",
    "parsing",
    "policy",
    "render",
    "request",
    "response",
    "retry",
    "schema",
    "security",
    "serialization",
    "sorting",
    "stats",
    "stream",
    "streaming",
    "sync",
    "taint",
    "validation",
    "warning",
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def first_sentence(text: str, limit: int = 220) -> str:
    cleaned = re.sub(r"\s+", " ", text.strip())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "..."


def signal_matches(text: str, term: str) -> bool:
    if " " in term or "'" in term:
        return term in text
    if term in STEM_SIGNAL_TERMS:
        return bool(re.search(rf"(?<![a-z0-9_]){re.escape(term)}[a-z0-9_]*", text))
    return bool(re.search(rf"(?<![a-z0-9_]){re.escape(term)}(?![a-z0-9_])", text))


def exact_signal_matches(text: str, term: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9_]){re.escape(term)}(?![a-z0-9_])", text))


def normalize_repo(url: str) -> str:
    repo = url.removeprefix("https://github.com/").removesuffix("/")
    return repo


def parse_toml(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    if tomllib is not None:
        return tomllib.loads(text)
    return parse_simple_toml(text)


def parse_simple_toml(text: str) -> dict:
    """Very small TOML subset parser for local DeepSWE task.toml files.

    It supports the constructs used by the downloaded task metadata: sections,
    dotted section names, strings, numbers, booleans, and one-line arrays. This
    avoids adding a dependency when running with Python < 3.11.
    """
    root: dict = {}
    current: dict = root
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[[") and line.endswith("]]"):
            parts = line[2:-2].strip().split(".")
            cur = root
            for part in parts[:-1]:
                cur = cur.setdefault(part, {})
            cur.setdefault(parts[-1], []).append({})
            current = cur[parts[-1]][-1]
            continue
        if line.startswith("[") and line.endswith("]"):
            current = root
            for part in line[1:-1].strip().split("."):
                current = current.setdefault(part, {})
            continue
        if "=" not in line:
            continue
        key, value = [part.strip() for part in line.split("=", 1)]
        current[key] = parse_simple_toml_value(value)
    return root


def parse_simple_toml_value(value: str):
    value = value.strip()
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        items = []
        for part in inner.split(","):
            part = part.strip()
            if part:
                items.append(parse_simple_toml_value(part))
        return items
    if value in {"true", "false"}:
        return value == "true"
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value


def requirement_signal_score(text: str) -> tuple[int, list[str]]:
    lowered = text.lower()
    signals = 0
    reasons: list[str] = []
    for word in ["must", "should", "ensure", "support", "preserve", "return", "expose"]:
        count = len(re.findall(rf"(?<![a-z0-9_]){word}(?![a-z0-9_])", lowered))
        if count:
            signals += min(count, 4)
            reasons.append(f"requirement wording: {word} x{count}")
    return min(signals, 12), reasons[:5]


def score_case(task_dir: Path) -> dict:
    task_id = task_dir.name
    task_toml = parse_toml(task_dir / "task.toml")
    metadata = task_toml.get("metadata", {})
    environment = task_toml.get("environment", {})
    verifier = task_toml.get("verifier", {})
    verifier_environment = verifier.get("environment", {})

    language = metadata.get("language", "")
    category = metadata.get("category", "")
    repo = normalize_repo(metadata.get("repository_url", ""))
    display_title = metadata.get("display_title", "")
    display_description = metadata.get("display_description", "")
    original_title = metadata.get("original_title", "")
    docker_image = environment.get("docker_image", "")

    instruction = read(task_dir / "instruction.md")
    test_config = read(task_dir / "tests" / "config.json")
    test_sh = read(task_dir / "tests" / "test.sh")
    test_patch = read(task_dir / "tests" / "test.patch")
    env_dockerfile = read(task_dir / "environment" / "Dockerfile")
    verifier_dockerfile = read(task_dir / "tests" / "Dockerfile")

    search_text = "\n".join(
        [task_id, display_title, display_description, original_title, instruction]
    ).lower()
    infra_text = "\n".join([instruction, test_sh, env_dockerfile, verifier_dockerfile]).lower()

    feasibility_score = 0
    ux_gap_score = 0
    infra_risk_score = 0
    feasibility_reasons: list[str] = []
    ux_gap_reasons: list[str] = []
    infra_risk_reasons: list[str] = []

    lang_score = LANGUAGE_FEASIBILITY_PRIOR.get(language, 0)
    feasibility_score += lang_score
    if lang_score:
        feasibility_reasons.append(f"language prior: {language}")

    category_score = CATEGORY_FEASIBILITY_PRIOR.get(category, 0)
    feasibility_score += category_score
    if category_score:
        feasibility_reasons.append(f"category prior: {category}")

    repo_score = KNOWN_HIGH_SIGNAL_REPOS.get(repo, 0)
    feasibility_score += repo_score
    if repo_score:
        feasibility_reasons.append(f"known high-signal repo: {repo}")

    if task_id in ALREADY_IMPORTED:
        feasibility_score += 8
        feasibility_reasons.append("already imported locally")

    instr_len = len(instruction)
    if instr_len <= 1800:
        feasibility_score += 12
        feasibility_reasons.append("short DeepSWE instruction")
    elif instr_len <= 3500:
        feasibility_score += 8
        feasibility_reasons.append("moderate DeepSWE instruction")
    elif instr_len <= 6000:
        feasibility_score += 3
    else:
        feasibility_score -= 6
        feasibility_reasons.append("long/noisy DeepSWE instruction")

    if len(test_config) <= 10000:
        feasibility_score += 6
        feasibility_reasons.append("small verifier config")
    elif len(test_config) <= 50000:
        feasibility_score += 2
    elif len(test_config) >= 200000:
        feasibility_score -= 12
        infra_risk_score += 8
        feasibility_reasons.append("very large verifier config")
        infra_risk_reasons.append("very large verifier config")
    elif len(test_config) >= 100000:
        feasibility_score -= 8
        infra_risk_score += 5
        feasibility_reasons.append("large verifier config")
        infra_risk_reasons.append("large verifier config")

    if len(test_patch) >= 100000:
        infra_risk_score += 8
        infra_risk_reasons.append("large verifier patch")
    elif len(test_patch) >= 50000:
        infra_risk_score += 4
        infra_risk_reasons.append("moderate verifier patch")

    for term, points in UX_GAP_TERMS.items():
        if signal_matches(search_text, term):
            ux_gap_score += points
            ux_gap_reasons.append(f"UX-gap signal: {term}")

    req_score, req_reasons = requirement_signal_score(instruction)
    ux_gap_score += req_score
    ux_gap_reasons.extend(req_reasons)

    if signal_matches(search_text, "expected") and (
        exact_signal_matches(search_text, "actual")
        or exact_signal_matches(search_text, "got")
        or exact_signal_matches(search_text, "instead")
    ):
        ux_gap_score += 5
        ux_gap_reasons.append("explicit expected-vs-actual behavior")
    if "```" in instruction:
        ux_gap_score += 4
        ux_gap_reasons.append("reproducible user example")

    for term, points in INFRA_RISK_TERMS.items():
        if signal_matches(infra_text, term):
            infra_risk_score += points
            infra_risk_reasons.append(f"infra-risk signal: {term}")

    memory_mb = int(environment.get("memory_mb", 0) or 0)
    storage_mb = int(environment.get("storage_mb", 0) or 0)
    verifier_memory_mb = int(verifier_environment.get("memory_mb", 0) or 0)
    verifier_storage_mb = int(verifier_environment.get("storage_mb", 0) or 0)
    timeout_sec = float(environment.get("timeout_sec", 0) or 0)
    verifier_timeout_sec = float(verifier.get("timeout_sec", 0) or 0)

    if max(memory_mb, verifier_memory_mb) >= 16000:
        infra_risk_score += 8
        infra_risk_reasons.append("high memory requirement")
    elif max(memory_mb, verifier_memory_mb) >= 8192:
        infra_risk_score += 3
        infra_risk_reasons.append("8GB memory requirement")
    if max(storage_mb, verifier_storage_mb) >= 30000:
        infra_risk_score += 8
        infra_risk_reasons.append("high storage requirement")
    elif max(storage_mb, verifier_storage_mb) >= 20000:
        infra_risk_score += 4
        infra_risk_reasons.append("20GB storage requirement")
    if max(timeout_sec, verifier_timeout_sec) >= 3600:
        infra_risk_score += 5
        infra_risk_reasons.append("long timeout")

    if task_toml.get("agent", {}).get("network_mode") == "no-network":
        infra_risk_score += 1
        infra_risk_reasons.append("raw task uses no-network mode")

    selection_score = feasibility_score + ux_gap_score
    local_validation_score = selection_score - min(infra_risk_score, 20)

    return {
        "task_id": task_id,
        "source": "DeepSWE",
        "language": language,
        "category": category,
        "repo": repo,
        "display_title": display_title,
        "display_description": display_description,
        "selection_score": selection_score,
        "score": selection_score,
        "feasibility_score": feasibility_score,
        "ux_gap_score": ux_gap_score,
        "infra_risk_score": infra_risk_score,
        "local_validation_score": local_validation_score,
        "instruction_chars": instr_len,
        "test_config_chars": len(test_config),
        "test_patch_chars": len(test_patch),
        "memory_mb": memory_mb,
        "storage_mb": storage_mb,
        "docker_image": docker_image,
        "instruction_preview": first_sentence(instruction),
        "feasibility_reasons": feasibility_reasons[:12],
        "ux_gap_reasons": ux_gap_reasons[:16],
        "infra_risk_reasons": infra_risk_reasons[:16],
        "raw_path": str(task_dir),
    }


def diverse_shortlist(rows: list[dict], limit: int = 30) -> list[dict]:
    language_targets = {
        "python": 12,
        "typescript": 8,
        "go": 6,
        "javascript": 2,
        "rust": 2,
    }
    selected: list[dict] = []
    selected_ids: set[str] = set()
    language_counts: Counter[str] = Counter()
    repo_counts: Counter[str] = Counter()

    for row in rows:
        if len(selected) >= limit:
            break
        if language_counts[row["language"]] >= language_targets.get(row["language"], 2):
            continue
        if repo_counts[row["repo"]] >= 2:
            continue
        selected.append(row)
        selected_ids.add(row["task_id"])
        language_counts[row["language"]] += 1
        repo_counts[row["repo"]] += 1

    for row in rows:
        if len(selected) >= limit:
            break
        if row["task_id"] in selected_ids:
            continue
        if repo_counts[row["repo"]] >= 3:
            continue
        selected.append(row)
        selected_ids.add(row["task_id"])
        language_counts[row["language"]] += 1
        repo_counts[row["repo"]] += 1

    return sorted(selected, key=lambda r: (-r["selection_score"], r["language"], r["task_id"]))


def write_csv(rows: list[dict]) -> None:
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "rank",
                "task_id",
                "language",
                "category",
                "repo",
                "selection_score",
                "ux_gap_score",
                "feasibility_score",
                "infra_risk_score",
                "local_validation_score",
                "instruction_chars",
                "test_config_chars",
                "test_patch_chars",
                "memory_mb",
                "storage_mb",
                "display_title",
                "instruction_preview",
                "ux_gap_reasons",
                "infra_risk_reasons",
            ],
        )
        writer.writeheader()
        for rank, row in enumerate(rows, 1):
            writer.writerow(
                {
                    "rank": rank,
                    "task_id": row["task_id"],
                    "language": row["language"],
                    "category": row["category"],
                    "repo": row["repo"],
                    "selection_score": row["selection_score"],
                    "ux_gap_score": row["ux_gap_score"],
                    "feasibility_score": row["feasibility_score"],
                    "infra_risk_score": row["infra_risk_score"],
                    "local_validation_score": row["local_validation_score"],
                    "instruction_chars": row["instruction_chars"],
                    "test_config_chars": row["test_config_chars"],
                    "test_patch_chars": row["test_patch_chars"],
                    "memory_mb": row["memory_mb"],
                    "storage_mb": row["storage_mb"],
                    "display_title": row["display_title"],
                    "instruction_preview": row["instruction_preview"],
                    "ux_gap_reasons": "; ".join(row["ux_gap_reasons"]),
                    "infra_risk_reasons": "; ".join(row["infra_risk_reasons"]),
                }
            )


def write_markdown(rows: list[dict], top: list[dict], diverse: list[dict], validation: list[dict]) -> None:
    lines = [
        "# DeepSWE Candidate Cases",
        "",
        "Static selector over downloaded raw DeepSWE tasks. This does not run Docker.",
        "",
        f"- Source root: `{ROOT}`",
        f"- Total tasks scanned: `{len(rows)}`",
        "- Score = feasibility score + UX-gap potential score.",
        "- Infra risk is shown for local validation planning; it is not used to reject research-worthy tasks.",
        "- Oracle solution patch size is not used.",
        "",
        "## Dataset Distribution",
        "",
        "### Languages",
        "",
    ]
    lang_counts = Counter(row["language"] for row in rows)
    for key, value in lang_counts.most_common():
        lines.append(f"- `{key}`: `{value}`")
    lines.extend(["", "### Categories", ""])
    cat_counts = Counter(row["category"] for row in rows)
    for key, value in cat_counts.most_common():
        lines.append(f"- `{key}`: `{value}`")

    def table(title: str, body: list[dict], note: str | None = None) -> None:
        lines.extend(["", f"## {title}", ""])
        if note:
            lines.extend([note, ""])
        lines.extend(
            [
                "| Rank | Task | Lang | Repo | Score | UX gap | Feas. | Infra risk | Title | Why suitable |",
                "|---:|---|---|---|---:|---:|---:|---:|---|---|",
            ]
        )
        for idx, row in enumerate(body, 1):
            why = "; ".join((row["ux_gap_reasons"] or row["feasibility_reasons"])[:4])
            lines.append(
                f"| {idx} | `{row['task_id']}` | `{row['language']}` | `{row['repo']}` | "
                f"{row['selection_score']} | {row['ux_gap_score']} | {row['feasibility_score']} | "
                f"{row['infra_risk_score']} | {row['display_title']} | {why} |"
            )

    table("Top 30 By Selection Score", top)
    table(
        "Diverse Shortlist",
        diverse,
        "This list limits repeated languages and repositories so it is better for experiment planning than the raw top-30.",
    )
    table(
        "Laptop Validation Order",
        validation,
        "This reorders the diverse shortlist by local validation convenience after preserving UX-oriented selection.",
    )

    lines.extend(
        [
            "",
            "## Recommended Raw Validation Command",
            "",
            "Run candidate cases one at a time or in very small batches on a laptop:",
            "",
            "```bash",
            "harbor run --path src/harbor/deepswe-raw/tasks/<task_id> \\",
            "  --jobs-dir data/jobs \\",
            "  --job-name deepswe-raw-<task_id>-oracle-<date> \\",
            "  --n-concurrent 1 \\",
            "  --agent oracle \\",
            "  --yes",
            "```",
        ]
    )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    rows = [score_case(p) for p in sorted(ROOT.iterdir()) if (p / "task.toml").exists()]
    rows.sort(key=lambda r: (-r["selection_score"], r["language"], r["task_id"]))
    top = rows[:30]
    diverse = diverse_shortlist(rows, 30)
    validation = sorted(
        diverse,
        key=lambda r: (-r["local_validation_score"], r["language"], r["task_id"]),
    )

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(
            {
                "source_root": str(ROOT),
                "n_tasks": len(rows),
                "language_counts": dict(Counter(row["language"] for row in rows).most_common()),
                "category_counts": dict(Counter(row["category"] for row in rows).most_common()),
                "repo_counts": dict(Counter(row["repo"] for row in rows).most_common()),
                "selection_policy": {
                    "goal": "Find DeepSWE cases suitable for persona-conditioned user-experience evaluation.",
                    "selection_score": "feasibility_score + ux_gap_score",
                    "positive_signals": [
                        "API/tooling behavior visible to users",
                        "multi-requirement tasks where planning and coverage matter",
                        "edge cases, malformed inputs, warnings, errors, streaming, concurrency, caching, formatting, and security-policy behavior",
                        "tasks where factual success and user satisfaction may diverge",
                    ],
                    "infra_risk_note": "Infra risk is recorded for local validation planning; it is not used to reject research-worthy tasks.",
                    "oracle_patch_note": "Oracle solution patch size is not used.",
                },
                "top_candidates": top,
                "diverse_shortlist": diverse,
                "laptop_validation_order": validation,
                "all_ranked": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    write_csv(rows)
    write_markdown(rows, top, diverse, validation)

    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"wrote {OUT_CSV}")
    print("top candidates:")
    for idx, row in enumerate(top[:10], 1):
        print(
            idx,
            row["task_id"],
            row["language"],
            row["repo"],
            "score",
            row["selection_score"],
            "ux",
            row["ux_gap_score"],
            "risk",
            row["infra_risk_score"],
        )
    print("diverse shortlist:")
    for idx, row in enumerate(diverse[:30], 1):
        print(
            idx,
            row["task_id"],
            row["language"],
            row["repo"],
            "score",
            row["selection_score"],
            "ux",
            row["ux_gap_score"],
            "risk",
            row["infra_risk_score"],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import json
import csv
import re
from pathlib import Path


ROOT = Path("src/harbor/swebench-verified-raw/swe-bench-verified")
OUT_JSON = Path("paper_material/swebench_verified_candidate_cases.json")
OUT_MD = Path("paper_material/swebench_verified_candidate_cases.md")
OUT_CSV = Path("paper_material/swebench_verified_all_ranked_cases.csv")

REPO_FEASIBILITY_PRIOR = {
    "django": 18,
    "sympy": 16,
    "pytest-dev": 14,
    "scikit-learn": 11,
    "sphinx-doc": 8,
    "matplotlib": 7,
    "pylint-dev": 6,
    "psf": 5,
}

UX_GAP_TERMS = {
    # Visible product behavior: tests can pass while the user still cares about exact UX.
    "error message": 10,
    "warning": 8,
    "deprecation": 7,
    "redirect": 8,
    "query string": 9,
    "display": 8,
    "render": 8,
    "rendering": 8,
    "html": 7,
    "unicode": 7,
    "latex": 7,
    "mathml": 7,
    "pprint": 7,
    "format": 6,
    "form": 6,
    "field": 5,
    "attribute": 5,
    "validation": 6,
    "exception": 6,
    "crash": 6,
    "url": 4,
    # Workflow/tooling experience: technically fixed but satisfaction depends on friction.
    "logging": 7,
    "fixture": 7,
    "pastebin": 7,
    "config": 6,
    "cache": 6,
    "home folder": 8,
    "xdg": 8,
    "backward compatibility": 8,
    "regression": 8,
    "no longer": 6,
    "doesn't": 5,
    "does not": 5,
    "drops": 6,
    "incorrect": 6,
    "wrong": 6,
    "expected": 4,
    "confusing": 7,
    "misleading": 7,
    "include": 3,
}

INFRA_RISK_TERMS = {
    "database": 4,
    "postgres": 8,
    "mysql": 8,
    "gis": 7,
    "network": 6,
    "thread": 5,
    "threading": 5,
    "multiprocessing": 5,
    "performance": 5,
    "benchmark": 5,
    "memory leak": 5,
    "segfault": 6,
    "cython": 5,
    "compiler": 5,
}

STEM_SIGNAL_TERMS = {
    "attribute",
    "cache",
    "config",
    "crash",
    "deprecation",
    "display",
    "exception",
    "field",
    "fixture",
    "form",
    "format",
    "include",
    "latex",
    "logging",
    "mathml",
    "pprint",
    "redirect",
    "render",
    "unicode",
    "url",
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


def score_case(task_dir: Path) -> dict:
    task_id = task_dir.name
    repo = task_id.split("__", 1)[0]
    instruction = read(task_dir / "instruction.md")
    test_config = read(task_dir / "tests" / "config.json")
    test_sh = read(task_dir / "tests" / "test.sh")
    lower = instruction.lower()
    test_lower = test_sh.lower()

    feasibility_score = 0
    ux_gap_score = 0
    infra_risk_score = 0
    reasons: list[str] = []
    ux_gap_reasons: list[str] = []
    infra_risk_reasons: list[str] = []

    repo_score = REPO_FEASIBILITY_PRIOR.get(repo, 0)
    feasibility_score += repo_score
    if repo_score:
        reasons.append(f"preferred repo family: {repo}")

    instr_len = len(instruction)
    if instr_len <= 1200:
        feasibility_score += 14
        reasons.append("short issue text")
    elif instr_len <= 2500:
        feasibility_score += 9
        reasons.append("moderate issue text")
    elif instr_len <= 4500:
        feasibility_score += 3
    else:
        feasibility_score -= 8
        reasons.append("long/noisy issue text")

    if len(test_config) <= 10000:
        feasibility_score += 6
        reasons.append("small verifier config")
    elif len(test_config) >= 50000:
        feasibility_score -= 8
        reasons.append("large verifier config")

    for term, points in UX_GAP_TERMS.items():
        if signal_matches(lower, term):
            ux_gap_score += points
            ux_gap_reasons.append(f"UX-gap signal: {term}")

    if signal_matches(lower, "expected") and (
        exact_signal_matches(lower, "actual") or exact_signal_matches(lower, "got")
    ):
        ux_gap_score += 5
        ux_gap_reasons.append("explicit expected-vs-actual behavior")
    if "```" in instruction:
        ux_gap_score += 3
        ux_gap_reasons.append("reproducible user example")

    for term, points in INFRA_RISK_TERMS.items():
        if exact_signal_matches(lower, term) or exact_signal_matches(test_lower, term):
            infra_risk_score += points
            infra_risk_reasons.append(f"infra-risk signal: {term}")

    if "pip install -e ." in test_sh:
        infra_risk_score += 2
        infra_risk_reasons.append("editable install in verifier")
    if exact_signal_matches(test_lower, "postgres") or exact_signal_matches(test_lower, "mysql"):
        infra_risk_score += 10
        infra_risk_reasons.append("database service in verifier")
    if "runtests.py" in test_sh and repo == "django":
        feasibility_score += 2

    selection_score = feasibility_score + ux_gap_score
    local_validation_score = selection_score - min(infra_risk_score, 12)

    return {
        "task_id": task_id,
        "repo": repo,
        "score": selection_score,
        "selection_score": selection_score,
        "feasibility_score": feasibility_score,
        "ux_gap_score": ux_gap_score,
        "infra_risk_score": infra_risk_score,
        "local_validation_score": local_validation_score,
        "instruction_chars": instr_len,
        "instruction_preview": first_sentence(instruction),
        "test_config_chars": len(test_config),
        "reasons": (reasons + ux_gap_reasons)[:10],
        "feasibility_reasons": reasons,
        "ux_gap_reasons": ux_gap_reasons[:12],
        "infra_risk_reasons": infra_risk_reasons[:12],
        "raw_path": str(task_dir),
    }


def main() -> int:
    rows = [score_case(p) for p in sorted(ROOT.iterdir()) if (p / "task.toml").exists()]
    rows.sort(key=lambda r: (-r["score"], r["repo"], r["task_id"]))
    top = rows[:30]
    by_repo: dict[str, int] = {}
    for row in rows:
        by_repo[row["repo"]] = by_repo.get(row["repo"], 0) + 1

    quotas = {
        "django": 10,
        "sympy": 5,
        "pytest-dev": 4,
        "scikit-learn": 4,
        "sphinx-doc": 3,
        "matplotlib": 2,
        "psf": 1,
        "pylint-dev": 1,
    }
    balanced: list[dict] = []
    used: set[str] = set()
    for repo, quota in quotas.items():
        picked = [r for r in rows if r["repo"] == repo and r["task_id"] not in used][:quota]
        balanced.extend(picked)
        used.update(r["task_id"] for r in picked)
    balanced.sort(key=lambda r: (-r["score"], r["repo"], r["task_id"]))
    validation_order = sorted(
        balanced,
        key=lambda r: (-r["local_validation_score"], r["repo"], r["task_id"]),
    )

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(
            {
                "source_root": str(ROOT),
                "n_tasks": len(rows),
                "repo_counts": dict(sorted(by_repo.items())),
                "selection_policy": {
                    "goal": "Find SWE-bench Verified cases that are likely suitable for later persona-conditioned user simulation.",
                    "positive_signals": [
                        "short or moderate user-visible issue text",
                        "Django/SymPy/pytest/scikit-learn tasks with concrete behavior",
                        "high potential for factual-solved vs user-experience-score divergence",
                        "clear UI/API/error/redirect/form/rendering/tooling behavior",
                    ],
                    "feasibility_signals": [
                        "repo family that has been practical for local adaptation",
                        "short or moderate issue text",
                        "small verifier config",
                    ],
                    "ux_gap_signals": [
                        "visible output, rendering, formatting, or HTML behavior",
                        "error/warning/deprecation message quality",
                        "workflow continuity such as redirects, query strings, logging, cache, config, or home-directory behavior",
                        "explicit expected-vs-actual examples",
                    ],
                    "infra_risk_signals": [
                        "large verifier config",
                        "database/network/compiler/performance-heavy issues",
                        "environment-heavy reports",
                    ],
                    "note": "Infra risk is recorded for local validation planning; it is not used to reject research-worthy UX-gap cases. Oracle solution patch size is not used.",
                },
                "top_candidates": top,
                "balanced_shortlist": balanced,
                "laptop_validation_order": validation_order,
                "all_ranked": rows,
            },
            indent=2,
        )
    )
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "rank",
                "task_id",
                "repo",
                "selection_score",
                "ux_gap_score",
                "feasibility_score",
                "infra_risk_score",
                "local_validation_score",
                "instruction_chars",
                "test_config_chars",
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
                    "repo": row["repo"],
                    "selection_score": row["selection_score"],
                    "ux_gap_score": row["ux_gap_score"],
                    "feasibility_score": row["feasibility_score"],
                    "infra_risk_score": row["infra_risk_score"],
                    "local_validation_score": row["local_validation_score"],
                    "instruction_chars": row["instruction_chars"],
                    "test_config_chars": row["test_config_chars"],
                    "instruction_preview": row["instruction_preview"],
                    "ux_gap_reasons": "; ".join(row["ux_gap_reasons"]),
                    "infra_risk_reasons": "; ".join(row["infra_risk_reasons"]),
                }
            )

    lines = [
        "# SWE-bench Verified Candidate Cases",
        "",
        "Static selector over downloaded raw SWE-bench Verified tasks. This does not run Docker.",
        "",
        f"- Source root: `{ROOT}`",
        f"- Total tasks scanned: `{len(rows)}`",
        "- Score = feasibility score + UX-gap potential score.",
        "- Infra risk is shown for laptop validation planning; it is not used to reject research-worthy tasks.",
        "- Oracle solution patch size is not used.",
        "",
        "## Top 30",
        "",
        "| Rank | Task | Repo | Score | UX gap | Feas. | Infra risk | Issue | Why suitable |",
        "|---:|---|---|---:|---:|---:|---:|---|---|",
    ]
    for idx, row in enumerate(top, 1):
        why = "; ".join((row["ux_gap_reasons"] or row["feasibility_reasons"])[:4])
        lines.append(
            f"| {idx} | `{row['task_id']}` | `{row['repo']}` | {row['score']} | "
            f"{row['ux_gap_score']} | {row['feasibility_score']} | {row['infra_risk_score']} | "
            f"{row['instruction_preview']} | {why} |"
        )
    lines.extend(
        [
            "",
            "## Balanced Shortlist",
            "",
            "This list is better for experiment planning than the raw top-30 because it avoids selecting only Django tasks.",
            "",
            "| Rank | Task | Repo | Score | UX gap | Feas. | Infra risk | Issue | Why suitable |",
            "|---:|---|---|---:|---:|---:|---:|---|---|",
        ]
    )
    for idx, row in enumerate(balanced, 1):
        why = "; ".join((row["ux_gap_reasons"] or row["feasibility_reasons"])[:4])
        lines.append(
            f"| {idx} | `{row['task_id']}` | `{row['repo']}` | {row['score']} | "
            f"{row['ux_gap_score']} | {row['feasibility_score']} | {row['infra_risk_score']} | "
            f"{row['instruction_preview']} | {why} |"
        )
    lines.extend(
        [
            "",
            "## Laptop Validation Order",
            "",
            "This reorders the balanced shortlist by local validation convenience after preserving the UX-oriented selection.",
            "",
            "| Rank | Task | Repo | Local validation | Selection | Infra risk |",
            "|---:|---|---|---:|---:|---:|",
        ]
    )
    for idx, row in enumerate(validation_order, 1):
        lines.append(
            f"| {idx} | `{row['task_id']}` | `{row['repo']}` | "
            f"{row['local_validation_score']} | {row['selection_score']} | {row['infra_risk_score']} |"
        )
    lines.extend(
        [
            "",
            "## Recommended Raw Validation Command",
            "",
            "Run candidate cases one at a time or in small batches on a laptop:",
            "",
            "```bash",
            "harbor run --path src/harbor/swebench-verified-raw/swe-bench-verified/<task_id> \\",
            "  --jobs-dir data/jobs \\",
            "  --job-name swebench-raw-<task_id>-oracle-<date> \\",
            "  --n-concurrent 1 \\",
            "  --agent oracle \\",
            "  --verifier-env UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \\",
            "  --verifier-env PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \\",
            "  --yes",
            "```",
        ]
    )
    OUT_MD.write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"wrote {OUT_CSV}")
    print("top candidates:")
    for idx, row in enumerate(top[:10], 1):
        print(idx, row["task_id"], row["score"], row["instruction_preview"])
    print("balanced shortlist:")
    for idx, row in enumerate(balanced[:30], 1):
        print(
            idx,
            row["task_id"],
            row["repo"],
            "score",
            row["score"],
            "ux",
            row["ux_gap_score"],
            "risk",
            row["infra_risk_score"],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

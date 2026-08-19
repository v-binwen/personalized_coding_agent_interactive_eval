#!/usr/bin/env python3
"""Build deterministic full-persona counterfactual pairs from matched tasks."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


REPO_TOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_TOP))

from src.personas import ConflictRuleSet  # noqa: E402
from src.scripts.select_task_persona_pairs import iter_personas  # noqa: E402


DEFAULT_SELECTION_SOURCE = (
    REPO_TOP / "paper_material/deepswe_persona_matching_diverse_93_20260817.json"
)
DEFAULT_PERSONA_DB = (
    REPO_TOP / "persona/persona_data/generated/persona-v1-seed-20260805"
)
DEFAULT_RULES = REPO_TOP / "persona/persona_data/conflict_rules/conflict_rules.json"
DEFAULT_TASK_ROOT = REPO_TOP / "src/harbor/persona-deepswe-matched-20260813"
DEFAULT_PLAN_OUTPUT = (
    REPO_TOP / "paper_material/deepswe_full93_paired_counterfactual_v5_20260818.json"
)
DEFAULT_PERSONA_OUTPUT = (
    REPO_TOP / "paper_material/deepswe_full93_paired_personas_v5_20260818.json"
)

TECHNICAL_CONTROL_FIELDS = (
    "role_family",
    "primary_domain",
    "primary_ecosystem",
    "preferred_language",
    "coding_expertise",
)
PREFERENCE_DISTANCE_FIELDS = (
    "testing_preference",
    "documentation_preference",
    "performance_sensitivity",
    "dependency_preference",
    "trust_in_agent",
    "explanation_demand",
    "review_granularity",
    "command_confirmation",
    "terminal_output_verbosity",
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection-source", type=Path, default=DEFAULT_SELECTION_SOURCE)
    parser.add_argument("--persona-db", type=Path, default=DEFAULT_PERSONA_DB)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--task-root", type=Path, default=DEFAULT_TASK_ROOT)
    parser.add_argument("--plan-output", type=Path, default=DEFAULT_PLAN_OUTPUT)
    parser.add_argument("--persona-output", type=Path, default=DEFAULT_PERSONA_OUTPUT)
    parser.add_argument("--minimum-match-score", type=int, default=40)
    parser.add_argument("--maximum-score-drop", type=int, default=25)
    parser.add_argument("--rubric-version", default="event-conditioned-hybrid-v5")
    parser.add_argument("--user-model", default="claude-opus-4-8")
    parser.add_argument("--sut-model", default="gpt-5.6-luna")
    parser.add_argument("--self-eval-model", default="claude-code:claude-opus-4-8")
    parser.add_argument("--independent-eval-model", default="copilot:gpt-5.6-sol")
    parser.add_argument("--normal-turns", type=int, default=8)
    parser.add_argument("--grace-turns", type=int, default=2)
    parser.add_argument(
        "--generated-at",
        help="Optional ISO timestamp for byte-for-byte reproduction of a prior plan.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace output files if they already exist.",
    )
    return parser.parse_args(argv)


def resolve_from_repo(path: Path) -> Path:
    return path.resolve() if path.is_absolute() else (REPO_TOP / path).resolve()


def relative_to_repo(path: Path) -> str:
    try:
        return path.relative_to(REPO_TOP).as_posix()
    except ValueError:
        return str(path)


def candidate_persona(candidate: dict) -> dict:
    persona = candidate.get("persona")
    if not isinstance(persona, dict):
        raise ValueError("matching candidate is missing persona metadata")
    return persona


def candidate_persona_id(candidate: dict) -> str:
    persona_id = candidate_persona(candidate).get("persona_id")
    if not isinstance(persona_id, str) or not persona_id:
        raise ValueError("matching candidate is missing persona_id")
    return persona_id


def field_profile(persona: dict, fields: Iterable[str]) -> dict[str, str]:
    profile: dict[str, str] = {}
    for field in fields:
        value = persona.get(field)
        if not isinstance(value, str) or not value:
            raise ValueError(
                f"persona {persona.get('persona_id', '<unknown>')} is missing {field}"
            )
        profile[field] = value
    return profile


def hamming_distance(
    left: dict,
    right: dict,
    fields: Iterable[str] = PREFERENCE_DISTANCE_FIELDS,
) -> int:
    left_profile = field_profile(left, fields)
    right_profile = field_profile(right, fields)
    return sum(left_profile[field] != right_profile[field] for field in left_profile)


def select_counterfactual(
    pair: dict,
    *,
    baseline_ids: set[str],
    used_counterfactual_ids: set[str],
    minimum_match_score: int,
    maximum_score_drop: int,
) -> tuple[dict, int]:
    baseline = pair.get("selected_persona") or pair.get("best_persona")
    if not isinstance(baseline, dict):
        raise ValueError(f"task {pair.get('task', {}).get('task_id')} has no baseline")

    baseline_persona = candidate_persona(baseline)
    baseline_technical = field_profile(
        baseline_persona, TECHNICAL_CONTROL_FIELDS
    )
    baseline_score = int(baseline.get("match_score") or 0)
    eligible: list[tuple[int, int, str, dict]] = []

    for candidate in pair.get("top_personas") or []:
        persona = candidate_persona(candidate)
        persona_id = candidate_persona_id(candidate)
        score = int(candidate.get("match_score") or 0)
        if persona_id in baseline_ids or persona_id in used_counterfactual_ids:
            continue
        if score < minimum_match_score or baseline_score - score > maximum_score_drop:
            continue
        if field_profile(persona, TECHNICAL_CONTROL_FIELDS) != baseline_technical:
            continue
        distance = hamming_distance(baseline_persona, persona)
        eligible.append((distance, score, persona_id, candidate))

    if not eligible:
        task_id = pair.get("task", {}).get("task_id", "<unknown>")
        raise ValueError(f"no eligible counterfactual for task {task_id}")

    distance, _score, _persona_id, selected = min(
        eligible,
        key=lambda row: (-row[0], -row[1], row[2]),
    )
    return selected, distance


def build_pair_plan(
    matching: dict,
    *,
    selection_source: Path,
    task_root: Path,
    minimum_match_score: int,
    maximum_score_drop: int,
    generated_at: str,
    rubric_version: str,
    protocol: dict,
) -> tuple[dict, set[str]]:
    source_pairs = matching.get("pairs")
    if not isinstance(source_pairs, list) or not source_pairs:
        raise ValueError("selection source contains no pairs")

    baseline_ids = {
        candidate_persona_id(pair.get("selected_persona") or pair.get("best_persona"))
        for pair in source_pairs
    }
    if len(baseline_ids) != len(source_pairs):
        raise ValueError("baseline personas must be globally unique")

    used_counterfactual_ids: set[str] = set()
    pair_rows: list[dict] = []
    task_rows: list[dict] = []
    distances: list[int] = []
    score_drops: list[int] = []

    for pair_index, source_pair in enumerate(source_pairs, 1):
        task = source_pair.get("task") or {}
        task_id = task.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError(f"pair {pair_index} is missing task_id")
        baseline = source_pair.get("selected_persona") or source_pair.get(
            "best_persona"
        )
        if not isinstance(baseline, dict):
            raise ValueError(f"task {task_id} has no selected baseline")
        counterfactual, distance = select_counterfactual(
            source_pair,
            baseline_ids=baseline_ids,
            used_counterfactual_ids=used_counterfactual_ids,
            minimum_match_score=minimum_match_score,
            maximum_score_drop=maximum_score_drop,
        )
        baseline_persona = candidate_persona(baseline)
        counterfactual_persona = candidate_persona(counterfactual)
        baseline_id = candidate_persona_id(baseline)
        counterfactual_id = candidate_persona_id(counterfactual)
        baseline_score = int(baseline.get("match_score") or 0)
        counterfactual_score = int(counterfactual.get("match_score") or 0)
        used_counterfactual_ids.add(counterfactual_id)
        distances.append(distance)
        score_drops.append(baseline_score - counterfactual_score)

        technical_controls = field_profile(
            baseline_persona, TECHNICAL_CONTROL_FIELDS
        )
        baseline_preferences = field_profile(
            baseline_persona, PREFERENCE_DISTANCE_FIELDS
        )
        counterfactual_preferences = field_profile(
            counterfactual_persona, PREFERENCE_DISTANCE_FIELDS
        )
        pair_rows.append(
            {
                "pair_index": pair_index,
                "task_id": task_id,
                "baseline_persona_id": baseline_id,
                "counterfactual_persona_id": counterfactual_id,
                "baseline_match_score": baseline_score,
                "counterfactual_match_score": counterfactual_score,
                "preference_hamming_distance": distance,
                "technical_controls": technical_controls,
                "baseline_preferences": baseline_preferences,
                "counterfactual_preferences": counterfactual_preferences,
            }
        )

        task_dir = task_root / f"deepswe-{task_id}"
        task_name = f"{task_root.name}/deepswe-{task_id}"
        task_path = relative_to_repo(task_dir)
        for condition, selected_id, selected_score, preferences in (
            ("baseline", baseline_id, baseline_score, baseline_preferences),
            (
                "counterfactual",
                counterfactual_id,
                counterfactual_score,
                counterfactual_preferences,
            ),
        ):
            task_row = {
                "pair_index": pair_index,
                "pair_id": task_id,
                "task_name": task_name,
                "task_path": task_path,
                "source_instance_id": task_id,
                "condition": condition,
                "selected_persona_id": selected_id,
                "selected_match_score": selected_score,
            }
            if condition == "counterfactual":
                task_row["baseline_persona_id"] = baseline_id
                task_row["preference_hamming_distance"] = distance
            task_row["preference_profile"] = [
                preferences[field] for field in PREFERENCE_DISTANCE_FIELDS
            ]
            task_rows.append(task_row)

    distance_counts = Counter(distances)
    plan = {
        "design": (
            "Full 93-task paired baseline/counterfactual experiment using "
            "internally consistent personas from the conflict-filtered database."
        ),
        "generated_at": generated_at,
        "selection_source": relative_to_repo(selection_source),
        "rubric_definition_version": rubric_version,
        "pair_count": len(pair_rows),
        "task_count": len(task_rows),
        "technical_control_fields": list(TECHNICAL_CONTROL_FIELDS),
        "preference_distance_fields": list(PREFERENCE_DISTANCE_FIELDS),
        "counterfactual_selection": {
            "exact_technical_control_match": True,
            "maximize_preference_hamming": True,
            "minimum_match_score": minimum_match_score,
            "maximum_selected_score_drop": maximum_score_drop,
            "unique_counterfactual_personas": True,
            "exclude_all_baseline_personas": True,
            "conflict_filtered_persona_database": True,
        },
        "selection_metrics": {
            "unique_baseline_personas": len(baseline_ids),
            "unique_counterfactual_personas": len(used_counterfactual_ids),
            "minimum_preference_hamming": min(distances),
            "mean_preference_hamming": round(sum(distances) / len(distances), 3),
            "maximum_preference_hamming": max(distances),
            "hamming_distribution": {
                str(distance): distance_counts[distance]
                for distance in sorted(distance_counts)
            },
            "maximum_match_score_drop": max(score_drops),
        },
        "protocol": protocol,
        "pairs": pair_rows,
        "tasks": task_rows,
    }
    return plan, baseline_ids | used_counterfactual_ids


def load_selected_personas(
    persona_db: Path,
    selected_ids: set[str],
    rules: ConflictRuleSet,
) -> list[dict]:
    selected: dict[str, dict] = {}
    for record in iter_personas(persona_db):
        persona_id = record.get("basic_information", {}).get("id")
        if persona_id not in selected_ids:
            continue
        conflict = rules.first_match(record)
        if conflict is not None:
            raise ValueError(
                f"selected persona {persona_id} violates conflict rule "
                f"{conflict.rule_id}"
            )
        selected[persona_id] = record
        if len(selected) == len(selected_ids):
            break

    missing = sorted(selected_ids - selected.keys())
    if missing:
        raise ValueError(f"selected personas missing from persona DB: {missing}")
    return [selected[persona_id] for persona_id in sorted(selected)]


def write_json(path: Path, payload: dict, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists; pass --overwrite to replace it: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.minimum_match_score < 0:
        raise ValueError("--minimum-match-score must be non-negative")
    if args.maximum_score_drop < 0:
        raise ValueError("--maximum-score-drop must be non-negative")
    if args.normal_turns <= 0 or args.grace_turns < 0:
        raise ValueError("turn limits are invalid")

    selection_source = resolve_from_repo(args.selection_source)
    persona_db = resolve_from_repo(args.persona_db)
    rules_path = resolve_from_repo(args.rules)
    task_root = resolve_from_repo(args.task_root)
    plan_output = resolve_from_repo(args.plan_output)
    persona_output = resolve_from_repo(args.persona_output)
    generated_at = args.generated_at or datetime.now(timezone.utc).isoformat()

    matching = json.loads(selection_source.read_text(encoding="utf-8"))
    protocol = {
        "user_model": args.user_model,
        "sut_model": args.sut_model,
        "self_eval_model": args.self_eval_model,
        "independent_eval_model": args.independent_eval_model,
        "normal_turns": args.normal_turns,
        "grace_turns": args.grace_turns,
    }
    plan, selected_ids = build_pair_plan(
        matching,
        selection_source=selection_source,
        task_root=task_root,
        minimum_match_score=args.minimum_match_score,
        maximum_score_drop=args.maximum_score_drop,
        generated_at=generated_at,
        rubric_version=args.rubric_version,
        protocol=protocol,
    )

    rules = ConflictRuleSet.load(rules_path)
    personas = load_selected_personas(persona_db, selected_ids, rules)
    compact_persona_db = {
        "source": relative_to_repo(persona_db),
        "conflict_rule_version": rules.version,
        "persona_count": len(personas),
        "personas": personas,
    }
    write_json(plan_output, plan, args.overwrite)
    write_json(persona_output, compact_persona_db, args.overwrite)

    metrics = plan["selection_metrics"]
    print(f"pairs selected: {plan['pair_count']}")
    print(f"tasks emitted: {plan['task_count']}")
    print(
        "preference Hamming distance: "
        f"min={metrics['minimum_preference_hamming']} "
        f"mean={metrics['mean_preference_hamming']} "
        f"max={metrics['maximum_preference_hamming']}"
    )
    print(f"maximum match-score drop: {metrics['maximum_match_score_drop']}")
    print(f"wrote {relative_to_repo(plan_output)}")
    print(f"wrote {relative_to_repo(persona_output)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

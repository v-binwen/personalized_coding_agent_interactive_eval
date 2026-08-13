#!/usr/bin/env python3
"""Generate static task-persona satisfaction rubrics with an LLM.

This is the rubric analogue of verify_task_persona_matches.py:

  verified task-persona matches
  + task context
  + matched persona profile
  -> one static, non-overlapping rubric for that unit

The generated rubric is intended to be fixed before the interaction starts.
eval.py can then load the saved rubric and score the final trajectory without
adding interaction-dependent dimensions.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


REPO_TOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_TOP))

from src.scripts.verify_task_persona_matches import (  # noqa: E402
    call_capi,
    compact_text,
    parse_json_object,
)


DEFAULT_MATCHES = REPO_TOP / "paper_material/task_persona_pair_verified_20_responses_gpt56.json"
DEFAULT_RECALL = REPO_TOP / "paper_material/task_persona_pair_recall_top200.json"
DEFAULT_OUT = REPO_TOP / "paper_material/task_persona_pair_rubrics_gpt56.json"
DEFAULT_MODEL = "responses:gpt-5.6-sol"


RUBRIC_SYSTEM = """You design static persona-first satisfaction rubrics for user-simulation evaluations of coding agents.

Your input is one task and one matched simulated software-user persona. Your job is to create a concise, non-overlapping questionnaire that the SAME simulated user can use after interacting with a coding agent.

Important constraints:
- The rubric is generated BEFORE the interaction and must not depend on what happens in the trajectory.
- Evaluate user experience from the persona's point of view, not hidden benchmark correctness.
- The task and persona are coupled for rubric design, but the task itself remains independent from persona.
- The rubric should be a PERSONA evaluation lens, not a task-correctness rubric. The task is only context for what happened; do not force a task-specific dimension.
- Every dimension must be anchored in stable persona preferences such as trust, evidence needs, command-control expectations, communication style, review granularity, risk tolerance, domain/repo expertise, dependency attitude, time sensitivity, and documentation expectations.
- Prefer persona-facing dimension keys such as evidence_confidence, command_control, communication_fit, review_workflow_fit, risk_scope_fit, autonomy_fit, domain_explanation_fit, or workflow_fit. Avoid keys that are merely names of task sub-requirements.
- Do not include generic correctness/completion/functional_outcome dimensions. Hidden task correctness is scored separately by a verifier.
- Assign weights from persona priority, not task correctness. The highest weights should go to the persona preferences that most strongly shape satisfaction in this interaction style.
- Use roughly: 0.30 for the single most dominant persona preference, 0.20-0.25 for major stable preferences, and 0.10-0.15 for secondary preferences. Adjust only when the persona clearly warrants it. Weights must sum to 1.0.
- Avoid overlapping dimensions. If two concerns are similar, merge them into one broader axis and define a clear boundary.
- Include only dimensions that are observable from human-visible transcript, visible agent messages, visible diff, and visible verification claims/evidence.
- Do not create separate dimensions for "trust", "evidence", "tests", and "traceability" unless the task/persona truly requires separate boundaries. Prefer one evidence-confidence dimension when possible.
- Return STRICT JSON only.
"""


PERSONA_FIELDS = [
    "persona_id",
    "name",
    "occupation",
    "role_family",
    "seniority",
    "years_of_experience",
    "primary_domain",
    "primary_ecosystem",
    "work_context",
    "repository_scale_experience",
    "maintenance_orientation",
    "preferred_language",
    "task_type_preference",
    "testing_preference",
    "documentation_preference",
    "performance_sensitivity",
    "dependency_preference",
    "trust_in_agent",
    "explanation_demand",
    "review_granularity",
    "command_confirmation",
    "terminal_output_verbosity",
    "coding_expertise",
    "repo_expertise",
    "language_expertise",
]


def read_text(path: Path, limit: int = 6000) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[:limit]


def normalize_task_id(task_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", task_id).strip("-").lower()


def load_recall_tasks(path: Path) -> dict[str, dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, Any]] = {}
    for pair in data.get("pairs") or []:
        task = pair.get("task") or {}
        tid = task.get("task_id")
        if tid:
            out[tid] = task
    return out


def load_recall_personas(path: Path) -> dict[str, dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, Any]] = {}
    for pair in data.get("pairs") or []:
        for cand in pair.get("top_personas") or []:
            persona = cand.get("persona") or {}
            pid = persona.get("persona_id")
            if pid and pid not in out:
                out[pid] = persona
    return out


def task_payload(task: dict[str, Any]) -> dict[str, Any]:
    raw_path = Path(task.get("raw_path") or "")
    instruction = read_text(raw_path / "instruction.md", 6000) if raw_path.exists() else ""
    return {
        "task_id": task.get("task_id"),
        "source": task.get("source"),
        "repo": task.get("repo"),
        "language": task.get("language"),
        "category": task.get("category"),
        "task_kind": task.get("task_kind"),
        "tags": task.get("tags") or [],
        "instruction_preview": task.get("instruction_preview"),
        "instruction": compact_text(instruction, 6000),
    }


def persona_payload(persona: dict[str, Any]) -> dict[str, Any]:
    return {k: persona.get(k) for k in PERSONA_FIELDS if k in persona}


def build_prompt(task: dict[str, Any], persona: dict[str, Any], match: dict[str, Any]) -> str:
    payload = {
        "task": task_payload(task),
        "matched_persona": persona_payload(persona),
        "match_rationale": {
            "decision": match.get("decision"),
            "reason": match.get("reason"),
            "likely_work_scenario": match.get("likely_work_scenario"),
        },
        "rubric_requirements": {
            "dimension_count": "4 to 6",
            "weights": "positive numbers summing to 1.0",
            "weight_policy": "Assign weights based only on stable persona priority. Do not increase a dimension's weight because it is closer to objective task correctness.",
            "score_scale": "1 to 5 Likert",
            "non_overlap": "Each dimension must evaluate a distinct user-experience concern.",
            "must_be_static": "Do not include dimensions that depend on interaction events that may or may not happen.",
            "must_be_persona_specific": "Every dimension must be anchored in the matched persona's stable preferences and work context.",
            "task_role": "Use the task only to make the persona lens concrete. Do not decompose the task into task-correctness dimensions.",
            "no_forced_task_dimension": "It is valid for zero rubric dimensions to be primarily task-specific.",
            "persona_anchor_requirement": "For each dimension, state which persona trait(s) make this dimension important.",
            "description_requirement": "For each dimension, include a direct description of what the judge should evaluate.",
        },
        "output_schema": {
            "task_id": task.get("task_id"),
            "persona_id": persona.get("persona_id"),
            "rubric": [
                {
                    "key": "short_snake_case",
                    "description": "clear definition of what this persona-centered dimension evaluates",
                    "question": "one question the same simulated user can answer after the interaction",
                    "weight": 0.2,
                    "weight_rationale": "why this weight follows persona priority relative to the other dimensions",
                    "rationale": "why this dimension matters for this task-persona unit",
                    "persona_anchor": ["trust_in_agent=low", "testing_preference=require-tests"],
                    "task_context": "optional: how this task makes the persona preference relevant; do not turn this into a correctness criterion",
                    "score_1": "what a 1 means",
                    "score_3": "what a 3 means",
                    "score_5": "what a 5 means",
                    "observable_evidence": ["visible agent response", "visible diff"],
                    "boundary": "what NOT to score here to avoid overlap",
                }
            ],
            "persona_rubric_summary": "brief explanation of how the rubric follows this persona's stable preferences",
            "overlap_notes": "brief explanation of merged/removed overlapping concerns and why task sub-requirements/correctness were not split into separate dimensions",
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _clean_key(raw: object, fallback: str) -> str:
    key = re.sub(r"[^a-z0-9_]+", "_", str(raw or "").lower()).strip("_")
    return key or fallback


def validate_rubric(parsed: dict[str, Any], task_id: str, persona_id: str) -> dict[str, Any]:
    items = parsed.get("rubric") or parsed.get("dimensions") or []
    if not isinstance(items, list):
        items = []
    clean: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            continue
        key = _clean_key(item.get("key"), f"dimension_{i}")
        if key in seen:
            continue
        question = compact_text(str(item.get("question") or ""), 400)
        if not question:
            continue
        description = compact_text(str(item.get("description") or ""), 500)
        if not description:
            description = question
        seen.add(key)
        try:
            weight = float(item.get("weight", 1.0))
        except (TypeError, ValueError):
            weight = 1.0
        clean.append(
            {
                "key": key,
                "description": description,
                "question": question,
                "weight": max(0.01, weight),
                "weight_rationale": compact_text(str(item.get("weight_rationale") or ""), 400),
                "source": "task_persona_llm",
                "rationale": compact_text(str(item.get("rationale") or ""), 400),
                "persona_anchor": item.get("persona_anchor") if isinstance(item.get("persona_anchor"), list) else [],
                "task_context": compact_text(str(item.get("task_context") or ""), 400),
                "score_1": compact_text(str(item.get("score_1") or ""), 300),
                "score_3": compact_text(str(item.get("score_3") or ""), 300),
                "score_5": compact_text(str(item.get("score_5") or ""), 300),
                "observable_evidence": item.get("observable_evidence") if isinstance(item.get("observable_evidence"), list) else [],
                "boundary": compact_text(str(item.get("boundary") or ""), 400),
            }
        )
    if not clean:
        raise ValueError("model returned no usable rubric dimensions")
    total = sum(float(item["weight"]) for item in clean)
    for item in clean:
        item["weight"] = round(float(item["weight"]) / total, 4)
    # Correct rounding drift on the last item for a clean sum.
    drift = round(1.0 - sum(float(item["weight"]) for item in clean), 4)
    clean[-1]["weight"] = round(float(clean[-1]["weight"]) + drift, 4)
    return {
        "task_id": task_id,
        "persona_id": persona_id,
        "rubric": clean,
        "persona_rubric_summary": compact_text(str(parsed.get("persona_rubric_summary") or ""), 800),
        "overlap_notes": compact_text(str(parsed.get("overlap_notes") or ""), 800),
    }


def iter_units(matches_path: Path, recall_path: Path, max_personas_per_task: int) -> list[dict[str, Any]]:
    matches_data = json.loads(matches_path.read_text(encoding="utf-8"))
    recall_tasks = load_recall_tasks(recall_path)
    recall_personas = load_recall_personas(recall_path)
    units: list[dict[str, Any]] = []
    for row in matches_data.get("results") or []:
        task_id = row.get("task_id")
        task = recall_tasks.get(task_id)
        if not task:
            continue
        for match in (row.get("matches") or [])[:max_personas_per_task]:
            pid = match.get("persona_id")
            persona = recall_personas.get(pid)
            if not persona:
                continue
            units.append({"task": task, "persona": persona, "match": match})
    return units


def iter_plan_units(plan_path: Path, recall_path: Path) -> list[dict[str, Any]]:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    recall_tasks = load_recall_tasks(recall_path)
    recall_personas = load_recall_personas(recall_path)
    units: list[dict[str, Any]] = []
    for row in plan.get("tasks") or []:
        task_id = row.get("source_instance_id") or row.get("task_id")
        persona_id = row.get("selected_persona_id") or row.get("persona_id")
        task = dict(recall_tasks.get(task_id) or {})
        persona = recall_personas.get(persona_id) or {}
        if not task or not persona:
            continue
        if row.get("task_path"):
            task["raw_path"] = row["task_path"]
        units.append({
            "task": task,
            "persona": persona,
            "match": {
                "decision": row.get("match_pool_decision") or row.get("decision"),
                "reason": row.get("match_reason") or row.get("reason"),
                "likely_work_scenario": row.get("likely_work_scenario"),
            },
        })
    return units


def write_task_rubric(task: dict[str, Any], persona_id: str, rubric: list[dict[str, Any]]) -> str:
    raw_path = Path(task.get("raw_path") or "")
    if not raw_path.exists():
        return ""
    out_dir = raw_path / "rubrics"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{persona_id}.json"
    out_path.write_text(json.dumps(rubric, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(out_path)


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--matches", type=Path, default=DEFAULT_MATCHES)
    ap.add_argument("--recall", type=Path, default=DEFAULT_RECALL)
    ap.add_argument("--plan", type=Path, default=None,
                    help="Optional run plan with selected task/persona units; overrides --matches iteration")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--task-id", action="append", default=[])
    ap.add_argument("--persona-id", action="append", default=[])
    ap.add_argument("--max-personas-per-task", type=int, default=1)
    ap.add_argument("--max-units", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--task-path-override", action="append", default=[],
                    help="Map task_id=path when writing rubrics into adapted task directories; can repeat")
    ap.add_argument("--write-task-files", action="store_true",
                    help="also write task/rubrics/<persona_id>.json beside each raw task")
    return ap.parse_args(argv)


def parse_task_path_overrides(items: list[str]) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for item in items:
        if "=" not in item:
            raise SystemExit(f"--task-path-override must be task_id=path, got {item!r}")
        tid, raw_path = item.split("=", 1)
        path = Path(raw_path)
        out[tid] = path if path.is_absolute() else REPO_TOP / path
    return out


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    matches_path = args.matches if args.matches.is_absolute() else REPO_TOP / args.matches
    recall_path = args.recall if args.recall.is_absolute() else REPO_TOP / args.recall
    out_path = args.out if args.out.is_absolute() else REPO_TOP / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    path_overrides = parse_task_path_overrides(args.task_path_override)

    if args.plan:
        plan_path = args.plan if args.plan.is_absolute() else REPO_TOP / args.plan
        units = iter_plan_units(plan_path, recall_path)
    else:
        units = iter_units(matches_path, recall_path, args.max_personas_per_task)
    if args.task_id:
        wanted = set(args.task_id)
        units = [u for u in units if u["task"].get("task_id") in wanted]
    if args.persona_id:
        wanted = set(args.persona_id)
        units = [u for u in units if u["persona"].get("persona_id") in wanted]
    if args.max_units:
        units = units[: args.max_units]

    results: list[dict[str, Any]] = []
    for i, unit in enumerate(units, 1):
        task = unit["task"]
        persona = unit["persona"]
        match = unit["match"]
        task_id = str(task.get("task_id") or "")
        persona_id = str(persona.get("persona_id") or "")
        prompt = build_prompt(task, persona, match)
        print(f"rubric {i}/{len(units)} {task_id} x {persona_id}", flush=True)
        if args.dry_run:
            row = {
                "task_id": task_id,
                "persona_id": persona_id,
                "prompt_preview": prompt[:3000],
                "rubric": [],
                "dry_run": True,
            }
        else:
            text = call_capi(args.model, RUBRIC_SYSTEM, prompt, args.max_tokens, args.timeout)
            parsed = parse_json_object(text)
            row = validate_rubric(parsed, task_id, persona_id)
            row["model"] = args.model
            row["raw_model_text"] = text
            if args.write_task_files:
                write_task = dict(task)
                if task_id in path_overrides:
                    write_task["raw_path"] = str(path_overrides[task_id])
                row["task_rubric_path"] = write_task_rubric(write_task, persona_id, row["rubric"])
        results.append(row)

    payload = {
        "model": args.model,
        "matches": str(matches_path.relative_to(REPO_TOP) if matches_path.is_relative_to(REPO_TOP) else matches_path),
        "recall": str(recall_path.relative_to(REPO_TOP) if recall_path.is_relative_to(REPO_TOP) else recall_path),
        "unit_count": len(results),
        "system_prompt": RUBRIC_SYSTEM,
        "results": results,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out_path.relative_to(REPO_TOP) if out_path.is_relative_to(REPO_TOP) else out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

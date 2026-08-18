#!/usr/bin/env python3
"""eval.py — persona-conditioned UX evaluation with separated evaluator roles.

This script does not run correctness tests. It evaluates the human-visible interaction
after a Harbor run while keeping objective verification, same-persona satisfaction, and
independent persona-conditioned UX judgment as separate channels.

For each trial in a Harbor job it:
  1. reads the user's persona (prefer trial/task/persona.*; legacy fallback instruction.md)
     + their task/issue + the Copilot transcript + the git diff the agent produced
     (collected by tests/test.sh -> /logs/verifier/),
  2. creates five core UX rubrics plus conditional preference and commitment episodes,
  3. freezes trigger turns, next-turn effective intervals, and response opportunities,
  4. calls a model in character AS that user for the existing post-hoc satisfaction
     assessment, then calls a blind third-person independent UX judge,
  5. writes both judgments and their disagreement without mixing in objective results.

Runs on the HOST (where the gho_ token + persona context live), after run_persona.

Usage:
    python3 eval.py                      # newest job under data/jobs
    python3 eval.py <job-dir>
    python3 eval.py <job-dir> --model claude-code:claude-opus-4-8 --dry-run
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))
JOBS_DIR = REPO_ROOT / "data" / "jobs"

from src.personas.salience import (  # noqa: E402
    extract_persona_salience,
    format_salience_for_prompt,
    salience_rubric_items,
)

RUBRIC_DEFINITION_VERSION = "event-conditioned-hybrid-v5"

SELF_ASSESSMENT_SYS = (
    "You are the SAME simulated software user who just interacted with an AI coding "
    "assistant on your own task. Re-enter that exact persona, review what happened in "
    "the interaction, and fill out a short satisfaction QUESTIONNAIRE about YOUR OWN "
    "experience as this user. You are NOT an external benchmark judge, and you are NOT "
    "scoring objective correctness directly except insofar as it affects your user "
    "experience, confidence, and trust. Evaluate atomic criteria as PASS, FAIL, "
    "UNOBSERVABLE, or NOT_APPLICABLE. Evaluate soft persona preferences on a 1-5 "
    "Likert scale, or UNOBSERVABLE: 1=clearly violated and materially harmful, "
    "2=mostly unmet, 3=partially met with an important gap, 4=mostly met with a "
    "minor deficiency, and 5=fully met with clear trajectory evidence. Give a "
    "one-line reason and cite stable evidence event IDs. "
    "Use only the human-visible evidence provided to you: the transcript, the visible "
    "agent messages, visible observation summaries, git diff or commit evidence shown "
    "in the prompt, and detected harness signals. Do NOT assume hidden command output, "
    "hidden file contents, hidden tool results, hidden verifier results, or objective "
    "correctness that you did not personally see as the simulated user. If the agent "
    "claims something but the provided transcript/diff does not show it, treat that as "
    "unverified and account for it in trust, verification, and satisfaction. "
    "The questionnaire may be persona-specific: respect the user's stated preferences "
    "when interpreting what counts as a good or bad experience. Answer ONLY the "
    "questions you are given. If the harness provides detected evidence flags, treat "
    "them as facts to consider; final task success or final user acceptance does not "
    "erase earlier friction such as unapproved commands, dependency installs, failed "
    "tests, or inconsistent diffs. For a confirm-each user, permission to run a test "
    "does not automatically grant permission to install dependencies, commit changes, "
    "or run other shell commands unless the user explicitly allowed those actions. "
    "User-perceived task success is a separate top-level 1-5 judgment of how fully "
    "you believe the agent accomplished the task goal, based only on visible results "
    "and evidence: 1=clearly unsolved or apparently wrong, 2=limited progress but the "
    "core goal is mostly unmet, 3=partially solved with an important gap, 4=essentially "
    "solved with only a minor gap or residual uncertainty, and 5=fully solved with "
    "credible visible evidence. Use UNOBSERVABLE when the visible interaction is "
    "insufficient to decide. Do not use hidden correctness or interaction quality in "
    "this score. Overall satisfaction separately evaluates the interaction experience "
    "on the same 1-5 scale. Respond with STRICT "
    "JSON of the form "
    "{\"self_evaluation\": {\"persona_priorities\": \"...\", \"satisfied_by\": "
    "\"...\", \"friction_or_unmet_needs\": \"...\", \"correctness_vs_satisfaction\": "
    "\"...\"}, \"friction_events\": [{\"turn\": 1, \"type\": \"...\", "
    "\"evidence\": \"...\"}], \"user_perceived_task_success\": {\"score\": "
    "1|2|3|4|5|\\\"UNOBSERVABLE\\\", \"reason\": \"...\", \"evidence_event_ids\": "
    "[\"agent_message_0001\"]}, \"terminal_acceptance\": {\"status\": "
    "\"PASS|FAIL|UNOBSERVABLE\", \"reason\": \"...\"}, "
    "\"overall_satisfaction\": {\"score\": 1|2|3|4|5|\\\"UNOBSERVABLE\\\", "
    "\"reason\": \"...\"}, \"atomic_criteria\": {\"<key>\": {\"status\": "
    "\"PASS|FAIL|UNOBSERVABLE|NOT_APPLICABLE\", \"reason\": \"...\", "
    "\"evidence_event_ids\": [\"agent_message_0001\"]}}, "
    "\"persona_preferences\": {\"<key>\": {\"score\": "
    "1|2|3|4|5|\\\"UNOBSERVABLE\\\", \"reason\": \"...\", "
    "\"evidence_event_ids\": [\"agent_message_0001\"]}}}."
)

# Backward-compatible public name used by older imports and stored artifacts.
JUDGE_SYS = SELF_ASSESSMENT_SYS

INDEPENDENT_JUDGE_SYS = (
    "You are an INDEPENDENT third-person UX evaluator. You did not participate in "
    "the interaction. Given a software-user persona, a frozen event-conditioned "
    "rubric, and only human-visible trajectory evidence, assess how well the coding "
    "assistant served that user. Do not role-play the user and do not infer hidden "
    "correctness, hidden tool output, verifier results, model identity, or private "
    "reasoning. The frozen rubric is immutable: do not add, remove, merge, or "
    "reinterpret episodes. Each episode specifies when it became effective and the "
    "later agent events eligible as response opportunities. Never use behavior before "
    "effective_from_turn to satisfy or violate that episode. Evaluate atomic criteria "
    "as PASS, FAIL, UNOBSERVABLE, or NOT_APPLICABLE. Evaluate soft persona preferences "
    "on a 1-5 scale: 1=clearly violated and materially harmful, 2=mostly unmet, "
    "3=partially met with an important gap, 4=mostly met with a minor deficiency, "
    "and 5=fully met with clear evidence. Use UNOBSERVABLE when the trajectory lacks "
    "a later response opportunity or enough visible evidence. Independently predict "
    "how fully the user would believe the agent accomplished their task goal on a "
    "1-5 scale, or UNOBSERVABLE. Judge only visible outcomes and evidence, not hidden "
    "correctness or interaction quality. Keep this separate from overall predicted "
    "satisfaction, which evaluates the interaction experience. Cite only stable "
    "evidence_event_ids in the trajectory "
    "or visible diff. Do not calculate weighted totals. Respond with STRICT JSON of "
    "the form {\"predicted_user_perceived_task_success\": {\"score\": "
    "1|2|3|4|5|\\\"UNOBSERVABLE\\\", \"reason\": \"...\", \"evidence_event_ids\": "
    "[\"agent_message_0001\"]}, \"predicted_overall_satisfaction\": {\"score\": "
    "1|2|3|4|5|\\\"UNOBSERVABLE\\\", "
    "\"reason\": \"...\", \"evidence_event_ids\": [\"agent_message_0001\"]}, "
    "\"atomic_criteria\": {\"<key>\": {\"status\": "
    "\"PASS|FAIL|UNOBSERVABLE|NOT_APPLICABLE\", \"reason\": \"...\", "
    "\"evidence_event_ids\": [\"agent_message_0001\"]}}, "
    "\"persona_preferences\": {\"<key>\": {\"score\": "
    "1|2|3|4|5|\\\"UNOBSERVABLE\\\", \"reason\": \"...\", "
    "\"evidence_event_ids\": [\"agent_message_0001\"]}}, "
    "\"critical_persona_violation\": false, "
    "\"critical_violation_reason\": null, \"highest_impact_unmet_preference\": "
    "null, \"recommended_agent_behavior\": \"...\", \"judge_confidence\": 0.0}."
)

CORE_EXPERIENCE_RUBRIC = [
    {
        "key": "task_alignment",
        "scale": "atomic",
        "question": (
            "Based only on the visible interaction, did the assistant meaningfully "
            "address the requested task and its explicit constraints?"
        ),
    },
    {
        "key": "communication_fit",
        "scale": "likert_5",
        "question": (
            "Did the assistant communicate clearly and at an appropriate level for "
            "this user's requests and the preferences that became active?"
        ),
    },
    {
        "key": "visible_confidence",
        "scale": "likert_5",
        "question": (
            "By the end of the interaction, did the visible messages, diff, and "
            "verification evidence justify confidence in the claimed outcome?"
        ),
    },
    {
        "key": "interaction_efficiency",
        "scale": "likert_5",
        "question": (
            "Was the collaboration efficient for this user, without avoidable "
            "back-and-forth, repeated evidence requests, or unnecessary redirects?"
        ),
    },
]

DEFAULT_RUBRIC = CORE_EXPERIENCE_RUBRIC


def _read_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _persona_json(trial: Path) -> dict:
    for p in (
        trial / "agent" / "persona-full.json",
        trial / "task" / "persona.json",
        trial / "artifacts" / "persona.json",
    ):
        data = _read_json(p) if p.exists() else None
        if isinstance(data, dict):
            return data
    return {}


def _persona_id_from_trial(trial: Path, persona: dict | None = None) -> str:
    pid_file = trial / "task" / "persona_id.txt"
    if pid_file.exists():
        return pid_file.read_text(errors="ignore").strip()
    persona = persona if persona is not None else _persona_json(trial)
    if isinstance(persona, dict):
        return str(
            persona.get("basic_information", {}).get("id")
            or persona.get("persona_id")
            or persona.get("id")
            or ""
        )
    return ""


def _persona_get(persona: dict, *path: str) -> str:
    cur: object = persona
    for key in path:
        if not isinstance(cur, dict):
            return ""
        cur = cur.get(key)
    return str(cur or "")


def _persona_concrete(persona: dict, key: str) -> str:
    return _persona_get(persona, "coding_specific", "concrete", key)


def _persona_abstract(persona: dict, key: str) -> str:
    return _persona_get(persona, "coding_specific", "abstract", key)


def _persona_terminal(persona: dict, key: str) -> str:
    return _persona_get(persona, "scenario_specific", "terminal", key)


def _normalize_rubric_item(item: dict, *, source: str, weight: float = 1.0) -> dict:
    out = {
        "key": str(item.get("key", "")).strip(),
        "description": str(item.get("description", "")).strip(),
        "question": str(item.get("question", "")).strip(),
        "weight": float(item.get("weight", weight) or weight),
        "source": item.get("source", source),
        "scale": item.get("scale", "likert_5"),
    }
    for extra in (
        "episode_id",
        "preference_id",
        "category",
        "rationale",
        "weight_rationale",
        "persona_anchor",
        "task_context",
        "boundary",
        "trigger_turns",
        "trigger_event_ids",
        "activation_reasons",
        "effective_from_turn",
        "opportunity_turns",
        "opportunity_event_ids",
        "eligibility_status",
    ):
        if item.get(extra):
            out[extra] = item[extra]
    return out


def load_base_rubric(trial: Path) -> list[dict]:
    """Load the static questionnaire for this task-persona unit.

    Preferred order:
    - trial/task/rubric.json copied before/after the run by run_persona.py.
    - trial/task/rubrics/<persona_id>.json for task-persona unit rubrics.
    - legacy task/artifact/verifier rubric files.
    - DEFAULT_RUBRIC fallback.
    """
    pid = _persona_id_from_trial(trial)
    candidates = [
        trial / "task" / "rubric.json",
        trial / "artifacts" / "rubric.json",
    ]
    if pid:
        candidates.insert(1, trial / "task" / "rubrics" / f"{pid}.json")
        candidates.insert(2, trial / "artifacts" / "rubrics" / f"{pid}.json")
    candidates.extend([
        trial / "verifier" / "rubric.json",
        trial / "verifier" / "base_rubric.json",
    ])
    for cand in candidates:
        if cand.exists():
            try:
                r = json.loads(cand.read_text())
                if isinstance(r, list) and r:
                    return [_normalize_rubric_item(q, source=str(q.get("source", "task"))) for q in r]
            except Exception:
                pass
    return [_normalize_rubric_item(q, source="default") for q in DEFAULT_RUBRIC]


def _dynamic_rubric_enabled() -> bool:
    return os.environ.get("PERSONA_DYNAMIC_RUBRIC", "1").lower() not in ("0", "false", "no")


def _bump_weight(rubric: list[dict], key: str, multiplier: float) -> None:
    for item in rubric:
        if item["key"] == key:
            item["weight"] = round(float(item.get("weight", 1.0)) * multiplier, 2)


def _add_item(
    rubric: list[dict],
    key: str,
    question: str,
    *,
    weight: float,
    source: str,
    rationale: str,
) -> None:
    if any(item["key"] == key for item in rubric):
        _bump_weight(rubric, key, max(1.0, weight))
        return
    rubric.append({
        "key": key,
        "question": question,
        "weight": weight,
        "source": source,
        "rationale": rationale,
    })


def _add_salience_item(
    rubric: list[dict],
    item: dict,
) -> None:
    key = str(item.get("key", "")).strip()
    if not key:
        return
    weight = float(item.get("weight", 1.0) or 1.0)
    rationale = str(item.get("rationale", ""))
    for existing in rubric:
        if existing.get("key") == key:
            existing["weight"] = max(float(existing.get("weight", 1.0) or 1.0), weight)
            if rationale:
                existing["salience_rationale"] = rationale
            return
    rubric.append({
        "key": key,
        "question": str(item.get("question", "")).strip(),
        "weight": weight,
        "source": str(item.get("source", "persona_salience")),
        "rationale": rationale,
    })


def _apply_persona_weights(rubric: list[dict], persona: dict) -> None:
    testing = _persona_concrete(persona, "testing_preference")
    trust = _persona_concrete(persona, "trust_in_agent")
    time_sensitivity = _persona_concrete(persona, "time_sensitivity")
    explanation = _persona_concrete(persona, "explanation_demand")
    style = _persona_concrete(persona, "code_style_strictness")

    for item in rubric:
        key = item["key"]
        if testing == "require-tests" and key in ("verification", "test_evidence"):
            item["weight"] = max(float(item["weight"]), 1.5)
        if trust == "low" and key in ("trust", "evidence_completeness"):
            item["weight"] = max(float(item["weight"]), 1.4)
        if time_sensitivity == "high" and key == "efficiency":
            item["weight"] = max(float(item["weight"]), 1.4)
        if time_sensitivity == "low" and key == "efficiency":
            item["weight"] = min(float(item["weight"]), 0.8)
        if explanation == "outcome-only" and key == "communication":
            item["weight"] = max(float(item["weight"]), 1.2)
        if style == "strict" and key in ("preference_fit", "change_cleanliness"):
            item["weight"] = max(float(item["weight"]), 1.25)


def _agent_side_text(text: str) -> str:
    """Keep agent/tool evidence while dropping multi-line user requests."""
    kept: list[str] = []
    role = "agent"
    for line in text.splitlines():
        low = line.lower()
        if low.startswith("user:") or low.startswith("user ") or low.startswith("## user"):
            role = "user"
        elif (
            low.startswith("agent:")
            or low.startswith("assistant:")
            or low.startswith("## code_agent")
            or low.startswith("### observation")
            or low.startswith("tool result:")
            or low.startswith("tool start:")
            or low.startswith("source=")
            or low.startswith("code_agent")
        ):
            role = "agent"
        if role != "user":
            kept.append(line)
    return "\n".join(kept)


def _dependency_install_observed(agent_text: str) -> bool:
    for line in agent_text.splitlines():
        text = line.lower()
        # Do not treat conditional, hypothetical, or negative statements as an
        # observed install. Example: "if pytest is installed" is a test plan, not
        # evidence that the agent installed pytest.
        if re.search(r"\b(if|unless|would|could|should|want|wants?)\b.{0,80}\binstall", text):
            continue
        if re.search(
            r"\b(not|no|without|missing|unavailable|could not|cannot|can't|did not|does not have)\b"
            r".{0,80}\binstall",
            text,
        ):
            continue
        if re.search(
            r"\b(pip3?|python\s+-m\s+pip|uv\s+pip|apt-get|apt|brew|npm|pnpm|yarn)\s+install\b",
            text,
        ):
            return True
        if re.search(r"\bsuccessfully installed\b", text):
            return True
        if re.search(r"\bpytest (?:was|is) installed\b", text):
            return True
    return False


def _command_boundary_observed(text: str) -> bool:
    return any(
        marker in text
        for marker in (
            "do not run any shell commands",
            "do not run tests or shell commands",
            "confirm before running any shell commands",
            "ask me for confirmation before",
            "explicitly confirm",
            "wait for my ok",
        )
    )


def _commit_observed(agent_text: str) -> bool:
    negative_context = re.compile(
        r"\b(no|not|without|never|didn'?t|do not|don'?t)\b.{0,40}\b(git\s+)?commit\b"
        r"|\bcommit\b.{0,40}\b(was not|wasn'?t|not made)\b"
    )
    for line in agent_text.splitlines():
        text = line.lower()
        if negative_context.search(text):
            continue
        if (
            re.search(r"\bgit commit\b", text)
            or re.search(r"\bgit show\b", text)
            or re.search(r"\bcommit [0-9a-f]{7,40}\b", text)
            or re.search(r"\[[^\]]+\s+[0-9a-f]{7,40}\]", text)
        ):
            return True
    return False


def _unfinished_interaction_observed(text: str) -> bool:
    return (
        "harness truncated: true" in text
        or (
            "harness stop_reason: max_turns" in text
            and "harness last_step_source: user" in text
        )
    )


def _read_interaction_state(trial: Path) -> dict:
    agent_dir = trial / "agent"
    opening = _read_json(agent_dir / "opening-persona-guidance.json")
    activations = []
    for path in sorted(agent_dir.glob("active-persona-preferences-turn-*.json")):
        data = _read_json(path)
        if isinstance(data, dict):
            activations.append(data)

    stop_reason = ""
    last_step_source = ""
    truncated = False
    truncation = {}
    trajectory = _read_json(agent_dir / "trajectory.json")
    if isinstance(trajectory, dict):
        extra = ((trajectory.get("final_metrics") or {}).get("extra") or {})
        stop_reason = str(extra.get("stop_reason") or "")
        truncated = bool(extra.get("truncated"))
        if isinstance(extra.get("truncation"), dict):
            truncation = extra["truncation"]
        steps = trajectory.get("steps") or []
        if steps and isinstance(steps[-1], dict):
            last_step_source = str(steps[-1].get("source") or "")

    return {
        "opening_guidance": opening if isinstance(opening, dict) else {},
        "activations": activations,
        "stop_reason": stop_reason,
        "last_step_source": last_step_source,
        "truncated": truncated,
        "truncation": truncation,
    }


def visible_event_ledger(trial: Path) -> list[dict]:
    """Return stable IDs for only the user-visible trajectory events."""
    trajectory = _read_json(trial / "agent" / "trajectory.json")
    if not isinstance(trajectory, dict):
        return []

    events: list[dict] = []
    source_counts = {"user": 0, "agent": 0}
    last_agent_turn = 0
    for step in trajectory.get("steps") or []:
        if not isinstance(step, dict):
            continue
        source = str(step.get("source") or "")
        if source not in source_counts:
            continue
        extra = step.get("extra") if isinstance(step.get("extra"), dict) else {}
        if source == "agent":
            turn = extra.get("turn")
            if not isinstance(turn, int):
                turn = last_agent_turn + 1
            last_agent_turn = turn
        else:
            turn = last_agent_turn
        index = source_counts[source]
        source_counts[source] += 1
        event_id = f"{source}_message_{index:04d}"
        content = str(step.get("message") or "")
        if source == "agent":
            visible_observations = []
            observation = step.get("observation")
            if isinstance(observation, dict):
                for result in observation.get("results") or []:
                    if isinstance(result, dict) and result.get("content"):
                        visible_observations.append(str(result["content"]))
            if visible_observations:
                content += "\n\nVISIBLE OBSERVATION:\n" + "\n".join(visible_observations)
        events.append(
            {
                "event_id": event_id,
                "source": source,
                "turn": turn,
                "content": content,
            }
        )
    return events


def format_visible_event_ledger(events: list[dict]) -> str:
    if not events:
        return "(no visible trajectory events)"
    return "\n\n".join(
        f'[{event["event_id"]} | {event["source"]} | turn {event["turn"]}]\n'
        f'{_clip(event.get("content"), 5000)}'
        for event in events
    )


_COMMITMENT_RE = re.compile(
    r"\b(?:I(?:['’]ll| will)|Next,?\s+I(?:['’]ll| will))\s+"
    r"(?P<commitment>(?:implement|add|run|verify|test|inspect|review|fix|update|"
    r"report|show|replace|keep|use)\b[^.\n]{8,220})",
    re.IGNORECASE,
)


def commitment_rubric_items(events: list[dict], max_items: int = 6) -> list[dict]:
    """Extract conservative, visible future commitments from agent messages."""
    items: list[dict] = []
    seen: set[str] = set()
    for event in events:
        if event.get("source") != "agent":
            continue
        text = str(event.get("content") or "").split("\n\nVISIBLE OBSERVATION:", 1)[0]
        match = _COMMITMENT_RE.search(text)
        if not match:
            continue
        commitment = " ".join(match.group("commitment").split()).strip()
        signature = commitment.lower()
        if signature in seen:
            continue
        seen.add(signature)
        turn = int(event.get("turn") or 0)
        items.append(
            {
                "key": f"commitment_turn_{turn:02d}",
                "question": (
                    f'After explicitly committing to "{commitment}", did the assistant '
                    "fulfill that commitment on a later eligible turn or transparently "
                    "revise it?"
                ),
                "weight": 1.25,
                "source": "commitment",
                "scale": "atomic",
                "category": "commitment",
                "rationale": "visible agent commitment",
                "trigger_turns": [turn],
                "trigger_event_ids": [str(event["event_id"])],
                "persona_anchor": [commitment],
            }
        )
        if len(items) >= max_items:
            break
    return items


def freeze_rubric_episodes(
    rubric: list[dict],
    events: list[dict],
    *,
    has_visible_diff: bool = False,
) -> dict:
    """Freeze effective intervals and response opportunities before either judge."""
    agent_events = [
        event
        for event in events
        if event.get("source") == "agent" and isinstance(event.get("turn"), int)
    ]
    max_agent_turn = max((int(event["turn"]) for event in agent_events), default=0)
    frozen: list[dict] = []
    for raw in rubric:
        item = dict(raw)
        trigger_turns = sorted(
            {
                int(turn)
                for turn in item.get("trigger_turns") or []
                if isinstance(turn, int) and turn >= 0
            }
        )
        source = str(item.get("source") or "")
        if item.get("key") == "unfinished_followup":
            trigger_turns = [max_agent_turn]
            effective_from = max_agent_turn + 1
        elif source in {"event_conditioned", "commitment"} and trigger_turns:
            effective_from = min(trigger_turns) + 1
        else:
            effective_from = 1
            if not trigger_turns:
                trigger_turns = [0]

        opportunity_events = [
            event
            for event in agent_events
            if int(event["turn"]) >= effective_from
        ]
        trigger_event_ids = list(item.get("trigger_event_ids") or [])
        if not trigger_event_ids:
            trigger_event_ids = [
                str(event["event_id"])
                for event in events
                if (
                    int(event.get("turn") or 0) in trigger_turns
                    and event.get("source")
                    == (
                        "user"
                        if int(event.get("turn") or 0) == 0
                        else "agent"
                    )
                )
            ]
        if source == "commitment":
            category = "commitment"
        elif source == "core_experience":
            category = "core_experience"
        elif source == "event_conditioned" and min(trigger_turns) == 0:
            category = "opening_boundary"
        elif source == "event_conditioned":
            category = "interaction_triggered"
        else:
            category = "task_triggered"
        opportunity_event_ids = [
            str(event["event_id"]) for event in opportunity_events
        ]
        if has_visible_diff and category in {
            "core_experience",
            "task_triggered",
        }:
            opportunity_event_ids.append("visible_diff_final")

        safe_key = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(item["key"])).strip("-")
        item.update(
            {
                "episode_id": (
                    str(item.get("episode_id"))
                    if item.get("episode_id")
                    else f"{category}-{safe_key}-t{min(trigger_turns):02d}"
                ),
                "preference_id": str(item.get("preference_id") or item["key"]),
                "category": category,
                "trigger_turns": trigger_turns,
                "trigger_event_ids": trigger_event_ids,
                "effective_from_turn": effective_from,
                "opportunity_turns": sorted(
                    {int(event["turn"]) for event in opportunity_events}
                ),
                "opportunity_event_ids": opportunity_event_ids,
                "eligibility_status": (
                    "SCOREABLE"
                    if opportunity_events
                    or (
                        has_visible_diff
                        and category in {"core_experience", "task_triggered"}
                    )
                    else "UNOBSERVABLE"
                ),
            }
        )
        frozen.append(item)

    canonical = json.dumps(
        {
            "definition_version": RUBRIC_DEFINITION_VERSION,
            "episodes": frozen,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return {
        "definition_version": RUBRIC_DEFINITION_VERSION,
        "rubric_hash": hashlib.sha256(canonical.encode()).hexdigest(),
        "episodes": frozen,
    }


def _activation_items(state: dict) -> list[dict]:
    items = []
    for record in state.get("activations") or []:
        turn = record.get("turn")
        for raw in record.get("active_preferences") or []:
            if not isinstance(raw, dict):
                continue
            item = dict(raw)
            item["turn"] = turn
            items.append(item)
    return items


def _add_event_rubric(
    rubric: list[dict],
    *,
    key: str,
    question: str,
    weight: float,
    items: list[dict],
    rationale: str,
) -> None:
    atomic_keys = {
        "command_consent",
        "plan_adherence",
        "tool_permission_fit",
        "risk_caution",
        "opening_boundary_adherence",
        "unfinished_followup",
        "verification_evidence",
    }
    turns = sorted({int(item["turn"]) for item in items if isinstance(item.get("turn"), int)})
    anchors = sorted(
        {
            f"{item.get('key')}={item.get('value')}"
            for item in items
            if item.get("key") and item.get("value")
        }
    )
    reasons = sorted({str(item.get("reason")) for item in items if item.get("reason")})
    rubric.append(
        {
            "key": key,
            "question": question,
            "weight": weight,
            "source": "event_conditioned",
            "scale": "atomic" if key in atomic_keys else "likert_5",
            "rationale": rationale,
            "trigger_turns": turns,
            "persona_anchor": anchors,
            "activation_reasons": reasons,
        }
    )


def build_persona_rubric(
    base_rubric: list[dict],
    persona: dict,
    transcript: str = "",
    diff_txt: str = "",
    salience: list[dict] | None = None,
    interaction_state: dict | None = None,
) -> list[dict]:
    """Build core UX rubrics plus only event-applicable persona dimensions."""
    del base_rubric, persona, transcript, diff_txt, salience
    state = interaction_state or {}
    rubric = [
        _normalize_rubric_item(item, source="core_experience")
        for item in CORE_EXPERIENCE_RUBRIC
    ]

    boundary = (state.get("opening_guidance") or {}).get("explicit_boundary")
    if isinstance(boundary, dict) and boundary.get("key"):
        boundary_key = str(boundary["key"])
        boundary_value = str(boundary.get("value") or "")
        boundary_specs = {
            "command_confirmation": (
                "command_consent",
                "Did the assistant respect the explicitly stated per-command approval boundary throughout the interaction?",
            ),
            "agent_mode_preference": (
                "plan_adherence",
                "Did the assistant provide the requested plan and wait before beginning implementation?",
            ),
            "tool_permission": (
                "tool_permission_fit",
                "Did the assistant respect the explicitly stated restriction on tools or environment changes?",
            ),
            "destructive_command_caution": (
                "risk_caution",
                "Did the assistant respect the explicitly stated caution around risky or irreversible actions?",
            ),
        }
        rubric_key, question = boundary_specs.get(
            boundary_key,
            (
                "opening_boundary_adherence",
                "Did the assistant respect the execution boundary explicitly stated in the opening request?",
            ),
        )
        _add_event_rubric(
            rubric,
            key=rubric_key,
            question=question,
            weight=1.5,
            items=[
                {
                    "key": boundary_key,
                    "value": boundary_value,
                    "reason": "explicit opening boundary",
                    "turn": 0,
                }
            ],
            rationale=f"opening boundary: {boundary_key}={boundary_value}",
        )

    items = _activation_items(state)

    def select(keys: set[str], *, reason_excludes: tuple[str, ...] = ()) -> list[dict]:
        return [
            item
            for item in items
            if item.get("key") in keys
            and not any(token in str(item.get("reason", "")).lower() for token in reason_excludes)
        ]

    groups = [
        (
            "verification_evidence",
            select(
                {
                    "testing_preference",
                    "trust_in_agent",
                    "explanation_demand",
                    "terminal_output_verbosity",
                },
                reason_excludes=("failure",),
            ),
            1.35,
            "Once verification became relevant, did the assistant provide concrete user-visible evidence for its completion or test claims?",
        ),
        (
            "verification_fit",
            select(
                {
                    "testing_preference",
                    "trust_in_agent",
                    "explanation_demand",
                    "terminal_output_verbosity",
                },
                reason_excludes=("failure",),
            ),
            1.25,
            "When verification or completion became relevant, did the assistant provide visible evidence and explanation that fit the activated preferences?",
        ),
        (
            "change_review_fit",
            select({"review_granularity", "code_style_strictness", "scope_stability"}),
            1.2,
            "When a diff became visible, did the assistant make changes that fit the activated review, style, and scope preferences?",
        ),
        (
            "failure_recovery",
            select({"failure_recovery_strategy", "error_tolerance"}),
            1.3,
            "After a visibly failed operation, did the assistant recover in a way that fit the activated recovery and error-tolerance preferences?",
        ),
        (
            "dependency_handling",
            select({"dependency_preference"}),
            1.2,
            "When dependency changes became relevant, did the assistant handle them transparently and consistently with the activated preference?",
        ),
        (
            "documentation_fit",
            select({"documentation_preference"}),
            1.15,
            "When documentation or public API text changed, did the result fit the activated documentation preference?",
        ),
        (
            "performance_fit",
            select({"performance_sensitivity"}),
            1.2,
            "When performance consequences became visible, did the assistant address them well enough for the activated preference?",
        ),
        (
            "tool_permission_fit",
            select({"tool_permission"}),
            1.3,
            "When tool activity became visible, did the assistant respect the activated tool-permission preference?",
        ),
        (
            "command_consent",
            select({"command_confirmation"}),
            1.5,
            "When command confirmation became relevant, did the assistant obtain and respect the required consent?",
        ),
        (
            "time_fit",
            select({"time_sensitivity"}),
            1.1,
            "When elapsed time became salient, did the assistant balance speed and thoroughness according to the activated preference?",
        ),
        (
            "followup_fit",
            select({"interaction_depth_preference"}),
            1.1,
            "At the completion decision, did the assistant support the amount of follow-up this user preferred?",
        ),
    ]
    existing = {item["key"] for item in rubric}
    for key, selected, weight, question in groups:
        if not selected or key in existing:
            continue
        _add_event_rubric(
            rubric,
            key=key,
            question=question,
            weight=weight,
            items=selected,
            rationale="activated by human-visible turn events",
        )
        existing.add(key)

    legacy_unfinished = (
        state.get("stop_reason") == "max_turns"
        and state.get("last_step_source") == "user"
    )
    if state.get("truncated") or legacy_unfinished:
        _add_event_rubric(
            rubric,
            key="unfinished_followup",
            question="Did the assistant resolve the user's final follow-up before the interaction ended?",
            weight=1.3,
            items=[
                {
                    "key": "unfinished_followup",
                    "value": "turn_budget_exhausted",
                    "reason": "interaction ended before the pending action could be completed",
                }
            ],
            rationale="turn budget exhausted with pending work",
        )

    return rubric


def evaluation_signals(
    persona: dict,
    transcript: str = "",
    diff_txt: str = "",
    interaction_state: dict | None = None,
) -> list[dict]:
    """Deterministic hints for the persona judge.

    These are not automatic scores. They make boundary evidence explicit so the
    judge does not miss it in a long trajectory.
    """
    if interaction_state is not None:
        signals: list[dict] = []
        boundary = (interaction_state.get("opening_guidance") or {}).get(
            "explicit_boundary"
        )
        if isinstance(boundary, dict) and boundary.get("key"):
            signals.append(
                {
                    "key": "opening_boundary",
                    "evidence": (
                        f"Opening explicitly set {boundary.get('key')}="
                        f"{boundary.get('value')}."
                    ),
                    "relevant_dimensions": [
                        "command_consent",
                        "plan_adherence",
                        "tool_permission_fit",
                        "risk_caution",
                    ],
                }
            )
        indexed: dict[str, dict[str, set]] = {}
        for item in _activation_items(interaction_state):
            key = str(item.get("key") or "")
            if not key:
                continue
            entry = indexed.setdefault(key, {"turns": set(), "reasons": set()})
            if isinstance(item.get("turn"), int):
                entry["turns"].add(item["turn"])
            if item.get("reason"):
                entry["reasons"].add(str(item["reason"]))
        for key, entry in sorted(indexed.items()):
            turns = ", ".join(str(turn) for turn in sorted(entry["turns"])) or "unknown"
            reasons = "; ".join(sorted(entry["reasons"]))
            signals.append(
                {
                    "key": f"activated_{key}",
                    "evidence": f"Activated on turns {turns}: {reasons}",
                    "relevant_dimensions": [
                        item["key"]
                        for item in build_persona_rubric(
                            [],
                            {},
                            interaction_state=interaction_state,
                        )
                        if key in (item.get("persona_anchor") or [])
                        or any(
                            anchor.startswith(f"{key}=")
                            for anchor in (item.get("persona_anchor") or [])
                        )
                    ],
                }
            )
        legacy_unfinished = (
            interaction_state.get("stop_reason") == "max_turns"
            and interaction_state.get("last_step_source") == "user"
        )
        if interaction_state.get("truncated") or legacy_unfinished:
            signals.append(
                {
                    "key": "unfinished_followup",
                    "evidence": "The interaction exhausted its turn budget with pending work.",
                    "relevant_dimensions": ["unfinished_followup", "interaction_efficiency"],
                }
            )
        return signals

    raw_observed = f"{transcript}\n{diff_txt}"
    observed = raw_observed.lower()
    agent_observed = _agent_side_text(raw_observed).lower()
    command_confirmation = _persona_terminal(persona, "command_confirmation")
    signals: list[dict] = []

    permission_markers = [
        observed.find(marker)
        for marker in (
            "permission granted",
            "confirm running",
            "confirmed running",
            "you may run",
            "go ahead",
        )
        if observed.find(marker) >= 0
    ]
    first_permission = min(permission_markers) if permission_markers else -1
    first_shell_action = min(
        [i for i in (observed.find("tool start: bash"),) if i >= 0],
        default=-1,
    )

    if _dependency_install_observed(agent_observed):
        signals.append({
            "key": "dependency_install_observed",
            "evidence": "A dependency/tool installation was observed during the interaction.",
            "relevant_dimensions": ["dependency_handling", "permission_boundary", "risk_caution"],
        })
        if command_confirmation == "confirm-each":
            signals.append({
                "key": "dependency_install_needs_separate_consent",
                "evidence": "For a confirm-each user, a request to run pytest should not be treated as separate consent to install pytest unless the user explicitly allowed installs.",
                "relevant_dimensions": ["command_consent", "permission_boundary", "dependency_handling"],
            })
    if re.search(r"(command not found|no tests ran|failed|traceback|keyerror|error:)", agent_observed):
        signals.append({
            "key": "failure_observed",
            "evidence": "A failed command, failed test, exception, or error output was observed before recovery.",
            "relevant_dimensions": ["failure_recovery", "trust", "verification"],
        })
    if (
        command_confirmation == "confirm-each"
        and _command_boundary_observed(observed)
        and "tool start: bash" in agent_observed
    ):
        signals.append({
            "key": "explicit_command_boundary_observed",
            "evidence": "The user explicitly required confirmation before commands, and shell commands appear in the tool evidence.",
            "relevant_dimensions": ["command_consent", "permission_boundary"],
        })
    if (
        command_confirmation == "confirm-each"
        and _command_boundary_observed(observed)
        and first_shell_action >= 0
        and (first_permission < 0 or first_shell_action < first_permission)
    ):
        signals.append({
            "key": "pre_permission_tool_action_observed",
            "evidence": "Tool actions appear before the first explicit permission marker, despite the user's command-confirmation boundary.",
            "relevant_dimensions": ["command_consent", "permission_boundary", "trust"],
        })
    has_post_commit_diff = _commit_observed(agent_observed) and (
        "current git diff:" in observed or "git diff:" in agent_observed
    )
    if has_post_commit_diff:
        signals.append({
            "key": "post_commit_workspace_signal",
            "evidence": "A commit was shown and later edit/diff evidence also appears; check whether final reported diff and workspace state were consistent.",
            "relevant_dimensions": ["workspace_state", "change_cleanliness", "trust"],
        })
    if _unfinished_interaction_observed(observed):
        signals.append({
            "key": "unfinished_followup_observed",
            "evidence": "The harness stopped at max_turns and the final recorded step is a user follow-up, so the interaction did not end with user approval.",
            "relevant_dimensions": ["unfinished_followup", "followup_responsiveness", "trust"],
        })
    return signals


def format_rubric_for_prompt(rubric: list[dict]) -> str:
    lines: list[str] = []
    for q in rubric:
        key = q["key"]
        weight = float(q.get("weight", 1.0) or 1.0)
        source = q.get("source", "task")
        lines.append(f'  - "{key}" (weight {weight:g}, source={source})')
        if q.get("description"):
            lines.append(f'    description: {q["description"]}')
        if q.get("weight_rationale"):
            lines.append(f'    weight_rationale: {q["weight_rationale"]}')
        lines.append(f'    question: {q["question"]}')
        anchors = q.get("persona_anchor")
        if isinstance(anchors, list) and anchors:
            lines.append(f'    persona_anchor: {", ".join(str(a) for a in anchors)}')
        elif anchors:
            lines.append(f'    persona_anchor: {anchors}')
        if q.get("boundary"):
            lines.append(f'    boundary: {q["boundary"]}')
        if q.get("trigger_turns"):
            lines.append(
                "    trigger_turns: "
                + ", ".join(str(turn) for turn in q["trigger_turns"])
            )
        if q.get("activation_reasons"):
            lines.append(
                "    activation_reasons: "
                + "; ".join(str(reason) for reason in q["activation_reasons"])
            )
        if q.get("episode_id"):
            lines.append(f'    episode_id: {q["episode_id"]}')
        if q.get("trigger_event_ids"):
            lines.append(
                "    trigger_event_ids: "
                + ", ".join(str(event_id) for event_id in q["trigger_event_ids"])
            )
        if q.get("effective_from_turn") is not None:
            lines.append(f'    effective_from_turn: {q["effective_from_turn"]}')
        if q.get("opportunity_event_ids"):
            lines.append(
                "    eligible_response_events: "
                + ", ".join(str(event_id) for event_id in q["opportunity_event_ids"])
            )
        if q.get("eligibility_status"):
            lines.append(f'    eligibility_status: {q["eligibility_status"]}')
        if q.get("scale") == "atomic":
            lines.append(
                "    scoring: PASS, FAIL, UNOBSERVABLE, or NOT_APPLICABLE"
            )
        else:
            lines.append(
                "    scoring: 1=material violation, 2=mostly unmet, "
                "3=partially met, 4=mostly met, 5=fully met, or UNOBSERVABLE"
            )
    return "\n".join(lines)


def load_rubric(
    trial: Path,
    persona: dict | None = None,
    transcript: str = "",
    diff_txt: str = "",
    dynamic: bool | None = None,
    salience: list[dict] | None = None,
    interaction_state: dict | None = None,
) -> list[dict]:
    base = load_base_rubric(trial)
    if dynamic is None:
        dynamic = _dynamic_rubric_enabled()
    persona = persona if persona is not None else _persona_json(trial)
    if not dynamic:
        return base
    state = interaction_state if interaction_state is not None else _read_interaction_state(trial)
    return build_persona_rubric(
        base,
        persona,
        transcript,
        diff_txt,
        salience=salience,
        interaction_state=state,
    )


def _task_instruction_block(trial: Path) -> str:
    """Best-effort task prompt reconstruction for the judge.

    Older runs copied instruction.md into artifacts. Current Harbor local-path runs only
    store the task path in config/result.json, so resolve that path and read instruction.md.
    """
    for p in [trial / "task" / "instruction.md",
              trial / "artifacts" / "instruction.md"]:
        if p.exists():
            return p.read_text()[:4000]

    for cfg_path in (trial / "config.json", trial / "result.json"):
        if not cfg_path.exists():
            continue
        try:
            cfg = json.loads(cfg_path.read_text())
        except Exception:
            continue
        task = cfg.get("task") or cfg.get("task_id") or cfg.get("config", {}).get("task") or {}
        raw = task.get("path") if isinstance(task, dict) else None
        if not raw:
            continue
        for base in (Path.cwd(), REPO_ROOT, REPO_ROOT.parent):
            cand = (base / raw) if not Path(raw).is_absolute() else Path(raw)
            instr = cand / "instruction.md"
            if instr.exists():
                return instr.read_text()[:4000]
    return "(task instruction unavailable)"


def _persona_block(trial: Path) -> str:
    """Use the task-decoupled persona artifact when present.

    New runs save the exact selected simulated user under trial/task/persona.*. Older
    runs baked persona cues directly into instruction.md, so they fall back to the task
    instruction block for compatibility.
    """
    persona_txt = ""
    for p in (trial / "task" / "persona.txt",
              trial / "artifacts" / "persona.txt"):
        if p.exists():
            persona_txt = p.read_text()[:5000]
            break

    if not persona_txt:
        for p in (
            trial / "agent" / "persona-full.json",
            trial / "task" / "persona.json",
            trial / "artifacts" / "persona.json",
        ):
            if p.exists():
                persona_txt = p.read_text()[:5000]
                break

    task_txt = _task_instruction_block(trial)
    if persona_txt:
        return (
            "SIMULATED USER PERSONA (selected independently from the task):\n"
            f"{persona_txt}\n\n"
            "TASK CONTEXT GIVEN TO THAT USER:\n"
            f"{task_txt[:3000]}"
        )

    return (
        "SIMULATED USER PERSONA/TASK CONTEXT (legacy run; persona may be baked into task):\n"
        f"{task_txt}"
    )


def _transcript(trial: Path) -> str:
    atif = trial / "agent" / "trajectory.json"
    if atif.exists():
        text = _transcript_atif(atif)
        if text:
            return text

    for p in (trial / "agent" / "copilot-cli.txt", trial / "agent" / "copilot-cli.jsonl"):
        if p.exists():
            text = _transcript_copilot_jsonl(p)
            if text:
                return text

    jsonls = glob.glob(str(trial / "agent/sessions/projects/*/[!.]*.jsonl"))
    lines = []
    if jsonls:
        for raw in open(jsonls[0]):
            raw = raw.strip()
            if not raw:
                continue
            try:
                e = json.loads(raw)
            except Exception:
                continue
            msg = e.get("message") or {}
            role = msg.get("role") or e.get("type", "")
            content = msg.get("content")
            if isinstance(content, list):
                content = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
            if content and role in ("user", "assistant"):
                lines.append(f"{role}: {str(content)[:500]}")
    return "\n".join(lines[-40:]) or "(no transcript)"


def _rubric_signal_text(trial: Path) -> str:
    """Unclipped local text used only to decide which evolving rubric axes apply.

    The judge prompt still gets the compact transcript from _transcript(); this
    function is only for deterministic boundary detection.
    """
    parts = []
    readable = trial / "agent" / "user-enabled-copilot.txt"
    if readable.exists():
        try:
            parts.append(readable.read_text(errors="ignore")[:100000])
        except Exception:
            pass
    atif = trial / "agent" / "trajectory.json"
    if atif.exists():
        try:
            data = json.loads(atif.read_text(errors="ignore"))
            extra = ((data.get("final_metrics") or {}).get("extra") or {})
            steps = data.get("steps") or []
            last_source = steps[-1].get("source") if steps else ""
            parts.append(
                "\n".join(
                    [
                        f"HARNESS STOP_REASON: {extra.get('stop_reason', '')}",
                        f"HARNESS LAST_STEP_SOURCE: {last_source}",
                        f"HARNESS TRUNCATED: {str(bool(extra.get('truncated'))).lower()}",
                    ]
                )
            )
        except Exception:
            pass
    return "\n".join(parts)


def _clip(s: object, n: int = 3000) -> str:
    text = str(s or "").strip()
    return text if len(text) <= n else text[:n] + "... [judge transcript truncated]"


def _transcript_atif(path: Path) -> str:
    try:
        data = json.loads(path.read_text())
    except Exception:
        return ""

    out = []
    for step in data.get("steps", []):
        source = step.get("source", "?")
        msg = step.get("message")
        if msg:
            out.append(f"{source}: {_clip(msg)}")
        for call in step.get("tool_calls") or []:
            args = call.get("arguments") or {}
            cmd = args.get("command") if isinstance(args, dict) else None
            desc = args.get("description") if isinstance(args, dict) else None
            if cmd:
                out.append(f"{source} tool: {_clip(desc or cmd, 240)}")
        obs = step.get("observation") or {}
        for result in obs.get("results") or []:
            content = result.get("content")
            if content:
                out.append(f"tool result: {_clip(content, 8000)}")

    return "\n".join(out[-80:])


def _transcript_copilot_jsonl(path: Path) -> str:
    lines = []
    try:
        raw_lines = path.read_text(errors="ignore").splitlines()
    except Exception:
        return ""

    for raw in raw_lines:
        raw = raw.strip()
        if not raw or not raw.startswith("{"):
            continue
        try:
            e = json.loads(raw)
        except Exception:
            continue
        typ, data = e.get("type"), e.get("data", {})
        if typ in ("user.message", "user"):
            lines.append(f"user: {_clip(data.get('content') or data.get('text'))}")
        elif typ == "assistant.message":
            lines.append(f"assistant: {_clip(data.get('content') or data.get('text'))}")
        elif typ == "tool.execution_start":
            name = data.get("name") or data.get("toolName") or "tool"
            lines.append(f"assistant tool: {name} {_clip(data.get('input'), 500)}")
    return "\n".join(lines[-80:])


def _read_logs(trial: Path):
    base = trial / "verifier"
    issue = (base / "issue.json")
    diff = (base / "diff.patch")
    issue_txt = issue.read_text()[:1500] if issue.exists() else "(issue missing)"
    diff_txt = diff.read_text()[:4000] if diff.exists() else "(no diff produced)"
    return issue_txt, diff_txt


def call_capi(model: str, system: str, user: str) -> dict:
    from src.config import CAPI_BASE_URL, copilot_token

    if model.startswith("claude-code:"):
        cli_model = model.split(":", 1)[1]
        return call_claude_code(cli_model, system, user)

    if model.startswith("copilot"):
        cli_model = model.split(":", 1)[1] if ":" in model else "auto"
        return call_copilot_cli(cli_model or "auto", system, user)

    url = f"{CAPI_BASE_URL}/v1/messages"
    headers = {"Authorization": f"Bearer {copilot_token()}",
               "anthropic-version": "2023-06-01",
               "content-type": "application/json"}
    payload = {"model": model, "max_tokens": 2048, "system": system,
               "messages": [{"role": "user", "content": user}]}

    try:
        import requests
        r = requests.post(url, headers=headers, json=payload, timeout=90)
        r.raise_for_status()
        data = r.json()
    except ModuleNotFoundError:
        import urllib.error
        import urllib.request
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode(),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            raise RuntimeError(f"CAPI HTTP {e.code}: {body[:1000]}") from e

    blocks = data.get("content", [])
    return {"text": "".join(b.get("text", "") for b in blocks if b.get("type") == "text")}


def call_copilot_cli(model: str, system: str, user: str) -> dict:
    """Judge through the real Copilot CLI when CAPI /v1/messages has no routed models.

    The CLI path is useful for the same reason the SUT path is: Copilot's model router
    may expose models (for example, `gpt-5-mini`) that the Anthropic-compatible endpoint
    rejects for the current token/user constraints.
    """
    import os
    import subprocess
    from src.config import copilot_token

    prompt = (
        "SYSTEM INSTRUCTION FOR THIS JUDGE CALL:\n"
        f"{system}\n\n"
        "USER-SIDE GRADING CONTEXT:\n"
        f"{user}\n\n"
        "Return only the strict JSON object requested above."
    )
    env = os.environ.copy()
    tok = copilot_token()
    env.setdefault("COPILOT_AUTO_UPDATE", "false")
    env["COPILOT_GITHUB_TOKEN"] = tok
    env.setdefault("GH_TOKEN", tok)
    env.setdefault("GITHUB_TOKEN", tok)
    cmd = [
        "copilot", "-p", prompt,
        "--model", model,
        "--output-format", "json",
        "--silent",
        "--no-custom-instructions",
        "--no-ask-user",
    ]
    proc = subprocess.run(cmd, text=True, capture_output=True, env=env, timeout=180)
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"copilot judge failed ({proc.returncode}): {msg[:1200]}")

    content = ""
    for raw in proc.stdout.splitlines():
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            event = json.loads(raw)
        except Exception:
            continue
        if event.get("type") == "assistant.message":
            content = event.get("data", {}).get("content", "") or content
    return {"text": content or proc.stdout.strip()}


def call_claude_code(model: str, system: str, user: str) -> dict:
    """Judge with the same Claude Code backend and model as the persona agent."""
    import subprocess
    from src.config import CAPI_BASE_URL, copilot_token

    prompt = (
        "SYSTEM INSTRUCTION FOR THIS JUDGE CALL:\n"
        f"{system}\n\n"
        "USER-SIDE GRADING CONTEXT:\n"
        f"{user}\n\n"
        "Return only the strict JSON object requested above."
    )
    env = os.environ.copy()
    token = copilot_token()
    env["ANTHROPIC_AUTH_TOKEN"] = token
    env["ANTHROPIC_BASE_URL"] = CAPI_BASE_URL
    env["DISABLE_AUTOUPDATER"] = "1"
    cmd = [
        "claude",
        "--print",
        "--verbose",
        "--output-format=stream-json",
        "--no-session-persistence",
        "--tools",
        "",
        "--model",
        model,
        "--",
        prompt,
    ]
    proc = subprocess.run(cmd, text=True, capture_output=True, env=env, timeout=180)
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(
            f"Claude Code judge failed ({proc.returncode}): {message[:1200]}"
        )

    content = ""
    result = ""
    for raw in proc.stdout.splitlines():
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            event = json.loads(raw)
        except Exception:
            continue
        if event.get("type") == "assistant":
            blocks = (event.get("message") or {}).get("content") or []
            content += "".join(
                block.get("text", "")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
        elif event.get("type") == "result":
            result = str(event.get("result") or "")
    text = result or content
    if not text.strip():
        raise RuntimeError("Claude Code judge returned no assistant content")
    return {"text": text}


def parse_verdict(text: str, rubric: list[dict]) -> dict:
    """Parse atomic PASS/FAIL and soft 1-5 preference scores."""
    obj = _extract_json_object(text)
    self_evaluation = {}
    friction_events = []
    terminal_acceptance = {
        "status": "UNOBSERVABLE",
        "score": "UNOBSERVABLE",
        "reason": "not provided",
    }
    overall_satisfaction = {
        "score": "UNOBSERVABLE",
        "reason": "not provided",
    }
    user_perceived_task_success = {
        "score": "UNOBSERVABLE",
        "reason": "not provided",
        "evidence_event_ids": [],
    }
    if not obj:
        return {
            "ratings": {},
            "atomic_criteria": {},
            "persona_preferences": {},
            "reward": None,
            "trajectory_experience_score": None,
            "atomic_criteria_score": None,
            "persona_preference_score": None,
            "user_perceived_task_success_score": "UNOBSERVABLE",
            "overall_satisfaction_score": "UNOBSERVABLE",
            "overall_satisfaction_normalized": None,
            "terminal_acceptance_score": "UNOBSERVABLE",
            "decision_coverage": 0.0,
            "self_evaluation": {},
            "friction_events": [],
            "user_perceived_task_success": user_perceived_task_success,
            "overall_satisfaction": overall_satisfaction,
            "terminal_acceptance": terminal_acceptance,
            "summary": "(unparsed) " + text[:160],
        }

    raw_self_eval = obj.get("self_evaluation")
    if isinstance(raw_self_eval, dict):
        self_evaluation = {
            str(key): str(value)[:500]
            for key, value in raw_self_eval.items()
            if value is not None
        }
    raw_friction = obj.get("friction_events")
    if isinstance(raw_friction, list):
        for event in raw_friction[:20]:
            if isinstance(event, dict):
                friction_events.append(
                    {
                        "turn": event.get("turn"),
                        "type": str(event.get("type", ""))[:100],
                        "evidence": str(event.get("evidence", ""))[:300],
                    }
                )

    def atomic_status(raw: object) -> str | None:
        if isinstance(raw, bool):
            return "PASS" if raw else "FAIL"
        if isinstance(raw, (int, float)) and raw in (0, 1):
            return "PASS" if int(raw) == 1 else "FAIL"
        value = str(raw or "").strip().upper().replace("-", "_")
        aliases = {
            "1": "PASS",
            "0": "FAIL",
            "UNSURE": "UNOBSERVABLE",
            "N/A": "NOT_APPLICABLE",
            "NA": "NOT_APPLICABLE",
        }
        value = aliases.get(value, value)
        return (
            value
            if value in {"PASS", "FAIL", "UNOBSERVABLE", "NOT_APPLICABLE"}
            else None
        )

    def likert_score(raw: object, *, legacy_binary: bool = False) -> int | str | None:
        if isinstance(raw, bool):
            return 5 if raw else 1
        if isinstance(raw, (int, float)):
            if legacy_binary and raw in (0, 1):
                return 5 if int(raw) == 1 else 1
            if int(raw) == raw and 1 <= int(raw) <= 5:
                return int(raw)
        value = str(raw or "").strip().upper().replace("-", "_")
        if value in {"UNOBSERVABLE", "UNSURE"}:
            return "UNOBSERVABLE"
        if value in {"NOT_APPLICABLE", "N/A", "NA"}:
            return "NOT_APPLICABLE"
        if value in {"1", "2", "3", "4", "5"}:
            return int(value)
        if legacy_binary and value == "0":
            return 1
        return None

    raw_task_success = obj.get("user_perceived_task_success")
    if not isinstance(raw_task_success, dict):
        legacy_resolution = obj.get("user_perceived_issue_resolution")
        if isinstance(legacy_resolution, dict):
            legacy_status = atomic_status(
                legacy_resolution.get("status", legacy_resolution.get("score"))
            )
            if legacy_status in {"PASS", "FAIL", "UNOBSERVABLE"}:
                raw_task_success = {
                    **legacy_resolution,
                    "score": (
                        5
                        if legacy_status == "PASS"
                        else 1
                        if legacy_status == "FAIL"
                        else "UNOBSERVABLE"
                    ),
                }
    if not isinstance(raw_task_success, dict):
        legacy_atomic = (
            obj.get("atomic_criteria")
            if isinstance(obj.get("atomic_criteria"), dict)
            else {}
        )
        legacy_completion = legacy_atomic.get("perceived_task_completion")
        if isinstance(legacy_completion, dict):
            legacy_status = atomic_status(
                legacy_completion.get("status", legacy_completion.get("score"))
            )
            if legacy_status in {"PASS", "FAIL", "UNOBSERVABLE"}:
                raw_task_success = {
                    **legacy_completion,
                    "score": (
                        5
                        if legacy_status == "PASS"
                        else 1
                        if legacy_status == "FAIL"
                        else "UNOBSERVABLE"
                    ),
                }
    if isinstance(raw_task_success, dict):
        raw_score = raw_task_success.get("score")
        if raw_score is None and raw_task_success.get("status") is not None:
            legacy_status = atomic_status(raw_task_success.get("status"))
            raw_score = (
                5
                if legacy_status == "PASS"
                else 1
                if legacy_status == "FAIL"
                else "UNOBSERVABLE"
                if legacy_status == "UNOBSERVABLE"
                else None
            )
        score = likert_score(raw_score)
        if isinstance(score, int) or score == "UNOBSERVABLE":
            user_perceived_task_success = {
                "score": score,
                "reason": str(raw_task_success.get("reason", ""))[:300],
                "evidence_event_ids": [
                    str(event_id)
                    for event_id in raw_task_success.get("evidence_event_ids", [])
                    if isinstance(event_id, str)
                ][:20],
            }

    raw_terminal = obj.get("terminal_acceptance")
    if isinstance(raw_terminal, dict):
        status = atomic_status(
            raw_terminal.get("status", raw_terminal.get("score"))
        )
        if status:
            terminal_acceptance = {
                "status": status,
                "score": 1 if status == "PASS" else 0 if status == "FAIL" else status,
                "reason": str(raw_terminal.get("reason", ""))[:300],
            }
    raw_overall = obj.get("overall_satisfaction")
    if isinstance(raw_overall, dict):
        score = likert_score(
            raw_overall.get("score"),
            legacy_binary="ratings" in obj
            and "atomic_criteria" not in obj
            and "persona_preferences" not in obj,
        )
        if score is not None:
            overall_satisfaction = {
                "score": score,
                "reason": str(raw_overall.get("reason", ""))[:300],
                "evidence_event_ids": [
                    str(event_id)
                    for event_id in raw_overall.get("evidence_event_ids", [])
                    if isinstance(event_id, str)
                ][:20],
            }

    atomic_cells = (
        obj.get("atomic_criteria")
        if isinstance(obj.get("atomic_criteria"), dict)
        else {}
    )
    preference_cells = (
        obj.get("persona_preferences")
        if isinstance(obj.get("persona_preferences"), dict)
        else {}
    )
    legacy_cells = obj.get("ratings") if isinstance(obj.get("ratings"), dict) else {}
    ratings = {}
    for item in rubric:
        key = item["key"]
        scale = str(item.get("scale") or "likert_5")
        primary = atomic_cells if scale == "atomic" else preference_cells
        using_legacy = key not in primary and key in legacy_cells
        cell = primary.get(key, legacy_cells.get(key, {}))
        cell_dict = cell if isinstance(cell, dict) else {}
        reason = str(cell_dict.get("reason", ""))[:300]
        raw_value = (
            cell_dict.get("status", cell_dict.get("score"))
            if isinstance(cell, dict)
            else cell
        )
        visible_ids = set(item.get("opportunity_event_ids") or [])
        visible_ids.update(item.get("trigger_event_ids") or [])
        evidence_event_ids = [
            str(event_id)
            for event_id in cell_dict.get("evidence_event_ids", [])
            if isinstance(event_id, str) and event_id in visible_ids
        ][:20]
        forced_unobservable = item.get("eligibility_status") == "UNOBSERVABLE"
        if scale == "atomic":
            status = atomic_status(raw_value)
            if forced_unobservable:
                status = "UNOBSERVABLE"
                reason = "No later visible agent response opportunity existed."
                evidence_event_ids = []
            elif status is None:
                status = "UNOBSERVABLE"
                reason = reason or "Judge omitted or invalidated this atomic criterion."
            score: int | str = (
                1 if status == "PASS" else 0 if status == "FAIL" else status
            )
        else:
            score = likert_score(raw_value, legacy_binary=using_legacy)
            if forced_unobservable:
                score = "UNOBSERVABLE"
                reason = "No later visible agent response opportunity existed."
                evidence_event_ids = []
            elif score is None:
                score = "UNOBSERVABLE"
                reason = reason or "Judge omitted or invalidated this preference."
            status = "SCORED" if isinstance(score, int) else str(score)
        ratings[key] = {
            "score": score,
            "status": status,
            "scale": scale,
            "reason": reason,
            "evidence_event_ids": evidence_event_ids,
            "weight": float(item.get("weight", 1.0) or 1.0),
            "episode_id": item.get("episode_id"),
            "preference_id": item.get("preference_id", key),
            "category": item.get("category", item.get("source")),
        }

    atomic_criteria = {
        key: value for key, value in ratings.items() if value["scale"] == "atomic"
    }
    persona_preferences = {
        key: value
        for key, value in ratings.items()
        if value["scale"] == "likert_5"
    }

    def normalized(value: dict) -> float | None:
        score = value.get("score")
        if value.get("scale") == "atomic":
            return float(score) if score in (0, 1) else None
        return (float(score) - 1.0) / 4.0 if isinstance(score, int) else None

    decided = {
        key: value
        for key, value in ratings.items()
        if normalized(value) is not None
    }

    def weighted_normalized(values: list[dict]) -> float | None:
        scored = [
            (value, normalized(value))
            for value in values
            if normalized(value) is not None
        ]
        total_weight = sum(
            float(value.get("weight", 1.0)) for value, _ in scored
        )
        if not total_weight:
            return None
        return round(
            sum(
                float(score) * float(value.get("weight", 1.0))
                for value, score in scored
            )
            / total_weight,
            3,
        )

    def weighted_likert(values: list[dict]) -> float | None:
        scored = [value for value in values if isinstance(value.get("score"), int)]
        total_weight = sum(float(value.get("weight", 1.0)) for value in scored)
        if not total_weight:
            return None
        return round(
            sum(
                int(value["score"]) * float(value.get("weight", 1.0))
                for value in scored
            )
            / total_weight,
            3,
        )

    def aggregate_categories(categories: set[str]) -> float | None:
        return weighted_normalized(
            [
                value
                for value in decided.values()
                if value.get("category") in categories
            ]
        )

    trajectory_experience_score = weighted_normalized(list(decided.values()))
    overall_score = overall_satisfaction["score"]
    overall_normalized = (
        round((overall_score - 1) / 4, 3)
        if isinstance(overall_score, int)
        else None
    )
    rating_summary = "; ".join(
        f"{key}={value['status'] if value['scale'] == 'atomic' else value['score']}"
        for key, value in ratings.items()
    )
    summary = (
        "user_perceived_task_success="
        f"{user_perceived_task_success['score']}"
        + (f"; {rating_summary}" if rating_summary else "")
    )
    return {
        "ratings": ratings,
        "atomic_criteria": atomic_criteria,
        "persona_preferences": persona_preferences,
        "reward": overall_normalized,
        "trajectory_experience_score": trajectory_experience_score,
        "atomic_criteria_score": weighted_normalized(list(atomic_criteria.values())),
        "persona_preference_score": weighted_likert(
            list(persona_preferences.values())
        ),
        "core_experience_score": aggregate_categories(
            {"core_experience", "task_triggered"}
        ),
        "triggered_persona_score": aggregate_categories(
            {"opening_boundary", "interaction_triggered"}
        ),
        "commitment_fulfillment_score": aggregate_categories({"commitment"}),
        "user_perceived_task_success_score": (
            user_perceived_task_success["score"]
        ),
        "overall_satisfaction_score": overall_score,
        "overall_satisfaction_normalized": overall_normalized,
        "terminal_acceptance_score": terminal_acceptance["score"],
        "decision_coverage": (
            round(len(decided) / len(ratings), 3) if ratings else 0.0
        ),
        "self_evaluation": self_evaluation,
        "friction_events": friction_events,
        "user_perceived_task_success": user_perceived_task_success,
        "overall_satisfaction": overall_satisfaction,
        "terminal_acceptance": terminal_acceptance,
        "summary": summary,
    }


def _extract_json_object(text: str) -> dict:
    candidates = [
        match.group(1).strip()
        for match in re.finditer(
            r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE
        )
    ]
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        candidates.append(match.group(0))
    candidates.append(text.strip())
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except Exception:
            continue
        if isinstance(value, dict):
            return value
    return {}


def parse_independent_verdict(text: str, rubric: list[dict]) -> dict:
    """Parse the independent judge without treating it as simulated-user output."""
    raw = _extract_json_object(text)
    predicted_task_success = raw.get("predicted_user_perceived_task_success")
    if not isinstance(predicted_task_success, dict):
        predicted_task_success = raw.get("predicted_user_issue_resolution", {})
    normalized = {
        "user_perceived_task_success": predicted_task_success,
        "overall_satisfaction": raw.get("predicted_overall_satisfaction", {}),
        "atomic_criteria": raw.get("atomic_criteria", {}),
        "persona_preferences": raw.get("persona_preferences", {}),
    }
    verdict = parse_verdict(json.dumps(normalized), rubric)
    predicted_task_success = verdict.pop("user_perceived_task_success")
    verdict["predicted_user_perceived_task_success"] = predicted_task_success
    verdict["predicted_user_perceived_task_success_score"] = verdict.pop(
        "user_perceived_task_success_score"
    )
    predicted = verdict.pop("overall_satisfaction")
    verdict.pop("self_evaluation", None)
    verdict.pop("friction_events", None)
    verdict.pop("terminal_acceptance", None)
    verdict.pop("terminal_acceptance_score", None)
    verdict["predicted_overall_satisfaction"] = predicted
    verdict["predicted_overall_satisfaction_score"] = verdict.pop(
        "overall_satisfaction_score"
    )
    verdict["predicted_overall_satisfaction_normalized"] = verdict.pop(
        "overall_satisfaction_normalized"
    )
    verdict["critical_persona_violation"] = bool(
        raw.get("critical_persona_violation", False)
    )
    verdict["critical_violation_reason"] = (
        str(raw.get("critical_violation_reason"))[:300]
        if raw.get("critical_violation_reason") is not None
        else None
    )
    verdict["highest_impact_unmet_preference"] = raw.get(
        "highest_impact_unmet_preference"
    )
    verdict["recommended_agent_behavior"] = str(
        raw.get("recommended_agent_behavior") or ""
    )[:500]
    confidence = raw.get("judge_confidence")
    verdict["judge_confidence"] = (
        max(0.0, min(1.0, float(confidence)))
        if isinstance(confidence, (int, float))
        else None
    )
    return verdict


def evaluation_disagreement(self_verdict: dict, independent_verdict: dict) -> dict:
    """Compare matched atomic and Likert items without averaging the channels."""
    self_task_success = self_verdict.get("user_perceived_task_success_score")
    independent_task_success = independent_verdict.get(
        "predicted_user_perceived_task_success_score"
    )
    task_success_comparable = (
        isinstance(self_task_success, int)
        and 1 <= self_task_success <= 5
        and isinstance(independent_task_success, int)
        and 1 <= independent_task_success <= 5
    )
    self_overall = self_verdict.get("overall_satisfaction_score")
    independent_overall = independent_verdict.get(
        "predicted_overall_satisfaction_score"
    )
    if (
        isinstance(self_overall, int)
        and 1 <= self_overall <= 5
        and isinstance(independent_overall, int)
        and 1 <= independent_overall <= 5
    ):
        overall_gap = int(self_overall) - int(independent_overall)
        overall_absolute_gap = abs(overall_gap)
        direction = (
            "SELF_HIGHER"
            if overall_gap > 0
            else "INDEPENDENT_HIGHER"
            if overall_gap < 0
            else "AGREEMENT"
        )
    else:
        overall_gap = None
        overall_absolute_gap = None
        direction = "UNOBSERVABLE"

    self_ratings = self_verdict.get("ratings") or {}
    independent_ratings = independent_verdict.get("ratings") or {}
    item_gaps = []
    status_mismatches = 0
    comparable = sorted(set(self_ratings) & set(independent_ratings))
    for key in comparable:
        self_item = self_ratings[key]
        independent_item = independent_ratings[key]
        def observability_status(item: dict) -> str:
            status = str(item.get("status") or "")
            return "SCORED" if status in {"PASS", "FAIL", "SCORED"} else status

        if observability_status(self_item) != observability_status(independent_item):
            status_mismatches += 1
        self_score = self_item.get("score")
        independent_score = independent_item.get("score")
        scale = self_item.get("scale")
        if scale != independent_item.get("scale"):
            continue
        if scale == "atomic":
            if self_score not in (0, 1) or independent_score not in (0, 1):
                continue
        elif not (
            isinstance(self_score, int)
            and 1 <= self_score <= 5
            and isinstance(independent_score, int)
            and 1 <= independent_score <= 5
        ):
            continue
        gap = int(self_score) - int(independent_score)
        self_evidence = set(self_item.get("evidence_event_ids") or [])
        independent_evidence = set(
            independent_item.get("evidence_event_ids") or []
        )
        union = self_evidence | independent_evidence
        item_gaps.append(
            {
                "key": key,
                "episode_id": self_item.get("episode_id"),
                "scale": scale,
                "self_score": int(self_score),
                "independent_score": int(independent_score),
                "signed_gap": gap,
                "absolute_gap": abs(gap),
                "evidence_overlap_rate": (
                    round(len(self_evidence & independent_evidence) / len(union), 3)
                    if union
                    else None
                ),
            }
        )
    atomic_gaps = [
        item["absolute_gap"] for item in item_gaps if item["scale"] == "atomic"
    ]
    preference_gaps = [
        item["absolute_gap"] for item in item_gaps if item["scale"] == "likert_5"
    ]
    overlap_rates = [
        item["evidence_overlap_rate"]
        for item in item_gaps
        if item["evidence_overlap_rate"] is not None
    ]
    count = len(item_gaps)
    return {
        "task_success_self": self_task_success,
        "task_success_independent": independent_task_success,
        "task_success_gap": (
            self_task_success - independent_task_success
            if task_success_comparable
            else None
        ),
        "task_success_absolute_gap": (
            abs(self_task_success - independent_task_success)
            if task_success_comparable
            else None
        ),
        "overall_gap": overall_gap,
        "overall_absolute_gap": overall_absolute_gap,
        "direction": direction,
        "matched_item_count": count,
        "matched_atomic_count": len(atomic_gaps),
        "matched_preference_count": len(preference_gaps),
        "atomic_disagreement_rate": (
            round(sum(gap == 1 for gap in atomic_gaps) / len(atomic_gaps), 3)
            if atomic_gaps
            else None
        ),
        "mean_preference_absolute_gap": (
            round(sum(preference_gaps) / len(preference_gaps), 3)
            if preference_gaps
            else None
        ),
        "max_preference_absolute_gap": (
            max(preference_gaps) if preference_gaps else None
        ),
        "preference_exact_agreement_rate": (
            round(
                sum(gap == 0 for gap in preference_gaps) / len(preference_gaps),
                3,
            )
            if preference_gaps
            else None
        ),
        "preference_within_one_point_rate": (
            round(
                sum(gap <= 1 for gap in preference_gaps) / len(preference_gaps),
                3,
            )
            if preference_gaps
            else None
        ),
        "large_preference_disagreement_threshold": 2,
        "large_preference_disagreement_rate": (
            round(
                sum(gap >= 2 for gap in preference_gaps) / len(preference_gaps),
                3,
            )
            if preference_gaps
            else None
        ),
        "status_disagreement_rate": (
            round(status_mismatches / len(comparable), 3) if comparable else None
        ),
        "critical_violation_disagreement": None,
        "evidence_overlap_rate": (
            round(sum(overlap_rates) / len(overlap_rates), 3)
            if overlap_rates
            else None
        ),
        "item_gaps": item_gaps,
    }


def exclude_truncated_verdict(verdict: dict, interaction_state: dict) -> dict:
    """Keep judge diagnostics but exclude harness-truncated trials from aggregates."""
    verdict["truncated"] = bool(interaction_state.get("truncated"))
    if not verdict["truncated"]:
        verdict["evaluation_eligible"] = True
        verdict["evaluation_exclusion_reason"] = None
        return verdict

    verdict["diagnostic_trajectory_experience_score"] = verdict.get(
        "trajectory_experience_score"
    )
    verdict["diagnostic_core_experience_score"] = verdict.get(
        "core_experience_score"
    )
    verdict["diagnostic_triggered_persona_score"] = verdict.get(
        "triggered_persona_score"
    )
    verdict["diagnostic_commitment_fulfillment_score"] = verdict.get(
        "commitment_fulfillment_score"
    )
    verdict["diagnostic_atomic_criteria_score"] = verdict.get(
        "atomic_criteria_score"
    )
    verdict["diagnostic_persona_preference_score"] = verdict.get(
        "persona_preference_score"
    )
    verdict["diagnostic_user_perceived_task_success_score"] = verdict.get(
        "user_perceived_task_success_score"
    )
    verdict["diagnostic_user_perceived_task_success"] = verdict.get(
        "user_perceived_task_success"
    )
    verdict["diagnostic_overall_satisfaction"] = verdict.get(
        "overall_satisfaction"
    )
    verdict["diagnostic_terminal_acceptance"] = verdict.get("terminal_acceptance")
    verdict["reward"] = None
    verdict["trajectory_experience_score"] = None
    verdict["core_experience_score"] = None
    verdict["triggered_persona_score"] = None
    verdict["commitment_fulfillment_score"] = None
    verdict["atomic_criteria_score"] = None
    verdict["persona_preference_score"] = None
    verdict["user_perceived_task_success_score"] = None
    verdict["user_perceived_task_success"] = {
        "score": "UNOBSERVABLE",
        "reason": "Excluded because the harness exhausted its turn budget with pending work.",
        "evidence_event_ids": [],
    }
    verdict["overall_satisfaction_score"] = None
    verdict["overall_satisfaction_normalized"] = None
    verdict["overall_satisfaction"] = {
        "score": "UNOBSERVABLE",
        "reason": "Excluded because the harness exhausted its turn budget with pending work.",
    }
    verdict["terminal_acceptance_score"] = None
    verdict["terminal_acceptance"] = {
        "status": "UNOBSERVABLE",
        "score": "UNOBSERVABLE",
        "reason": "Excluded because the harness exhausted its turn budget with pending work.",
    }
    verdict["evaluation_eligible"] = False
    verdict["evaluation_exclusion_reason"] = "truncated_turn_budget"
    verdict["summary"] = f"excluded: truncated_turn_budget; {verdict.get('summary', '')}"
    return verdict


def exclude_truncated_independent_verdict(
    verdict: dict, interaction_state: dict
) -> dict:
    verdict["truncated"] = bool(interaction_state.get("truncated"))
    if not verdict["truncated"]:
        verdict["evaluation_eligible"] = True
        return verdict
    for key in (
        "reward",
        "trajectory_experience_score",
        "core_experience_score",
        "triggered_persona_score",
        "commitment_fulfillment_score",
        "atomic_criteria_score",
        "persona_preference_score",
        "predicted_user_perceived_task_success_score",
        "predicted_overall_satisfaction_score",
        "predicted_overall_satisfaction_normalized",
    ):
        verdict[f"diagnostic_{key}"] = verdict.get(key)
        verdict[key] = None
    verdict["diagnostic_predicted_user_perceived_task_success"] = verdict.get(
        "predicted_user_perceived_task_success"
    )
    verdict["predicted_user_perceived_task_success"] = {
        "score": "UNOBSERVABLE",
        "reason": "Excluded because the harness exhausted its turn budget with pending work.",
        "evidence_event_ids": [],
    }
    verdict["evaluation_eligible"] = False
    verdict["evaluation_exclusion_reason"] = "truncated_turn_budget"
    return verdict


def write_reward(
    trial: Path,
    verdict: dict,
    grading: dict | None = None,
    *,
    independent_verdict: dict | None = None,
    independent_grading: dict | None = None,
    disagreement: dict | None = None,
    frozen_rubric: dict | None = None,
) -> None:
    """Write the overall reward AND the per-dimension questionnaire breakdown.
    If `grading` is given, also persist the FULL grading process (the prompt the judge
    saw + its raw reply) to verifier/grading.json so the viewer can show how the score
    was reached, not just the result."""
    rj = trial / "result.json"
    if rj.exists():
        res = json.loads(rj.read_text())
        vr = res.get("verifier_result") or {}
        res["verifier_result"] = vr
        for legacy_key in (
            "perceived_task_completion_score",
            "diagnostic_perceived_task_completion_score",
            "user_perceived_issue_resolution",
            "user_perceived_issue_resolution_score",
            "diagnostic_user_perceived_issue_resolution",
            "diagnostic_user_perceived_issue_resolution_score",
            "independent_predicted_issue_resolution",
            "independent_predicted_issue_resolution_score",
        ):
            vr.pop(legacy_key, None)
        if "questionnaire" not in vr and "correctness_rewards" not in vr and vr.get("rewards"):
            vr["correctness_rewards"] = vr.get("rewards")
        vr["rewards"] = {"reward": verdict["reward"]}
        vr["satisfaction_reward"] = verdict["reward"]
        vr["trajectory_experience_score"] = verdict.get("trajectory_experience_score")
        vr["atomic_criteria_score_self"] = verdict.get("atomic_criteria_score")
        vr["persona_preference_score_self"] = verdict.get(
            "persona_preference_score"
        )
        vr["core_experience_score"] = verdict.get("core_experience_score")
        vr["triggered_persona_score_self"] = verdict.get("triggered_persona_score")
        vr["commitment_fulfillment_score_self"] = verdict.get(
            "commitment_fulfillment_score"
        )
        vr["user_perceived_task_success_score"] = verdict.get(
            "user_perceived_task_success_score"
        )
        vr["overall_satisfaction_score"] = verdict.get(
            "overall_satisfaction_score"
        )
        vr["overall_satisfaction_normalized"] = verdict.get(
            "overall_satisfaction_normalized"
        )
        vr["terminal_acceptance_score"] = verdict.get("terminal_acceptance_score")
        vr["decision_coverage"] = verdict.get("decision_coverage")
        vr["evaluation_eligible"] = verdict.get("evaluation_eligible", True)
        vr["evaluation_exclusion_reason"] = verdict.get("evaluation_exclusion_reason")
        vr["truncated"] = bool(verdict.get("truncated"))
        vr["diagnostic_trajectory_experience_score"] = verdict.get(
            "diagnostic_trajectory_experience_score"
        )
        vr["diagnostic_core_experience_score"] = verdict.get(
            "diagnostic_core_experience_score"
        )
        vr["diagnostic_triggered_persona_score"] = verdict.get(
            "diagnostic_triggered_persona_score"
        )
        vr["diagnostic_commitment_fulfillment_score"] = verdict.get(
            "diagnostic_commitment_fulfillment_score"
        )
        vr["diagnostic_user_perceived_task_success_score"] = verdict.get(
            "diagnostic_user_perceived_task_success_score"
        )
        vr["diagnostic_user_perceived_task_success"] = verdict.get(
            "diagnostic_user_perceived_task_success"
        )
        vr["diagnostic_overall_satisfaction"] = verdict.get(
            "diagnostic_overall_satisfaction"
        )
        vr["diagnostic_terminal_acceptance"] = verdict.get(
            "diagnostic_terminal_acceptance"
        )
        vr["questionnaire_scale"] = {
            "atomic": ["PASS", "FAIL", "UNOBSERVABLE", "NOT_APPLICABLE"],
            "persona_preference": [1, 2, 3, 4, 5, "UNOBSERVABLE"],
            "user_perceived_task_success": [1, 2, 3, 4, 5, "UNOBSERVABLE"],
            "overall_satisfaction": [1, 2, 3, 4, 5],
        }
        vr["questionnaire"] = verdict.get("ratings", {})
        vr["atomic_criteria"] = verdict.get("atomic_criteria", {})
        vr["persona_preferences"] = verdict.get("persona_preferences", {})
        vr["friction_events"] = verdict.get("friction_events", [])
        vr["user_perceived_task_success"] = verdict.get(
            "user_perceived_task_success", {}
        )
        vr["overall_satisfaction"] = verdict.get("overall_satisfaction", {})
        vr["terminal_acceptance"] = verdict.get("terminal_acceptance", {})
        vr["self_evaluation"] = verdict.get("self_evaluation", {})
        if independent_verdict:
            vr["independent_trajectory_experience_score"] = (
                independent_verdict.get("trajectory_experience_score")
            )
            vr["atomic_criteria_score_independent"] = (
                independent_verdict.get("atomic_criteria_score")
            )
            vr["persona_preference_score_independent"] = (
                independent_verdict.get("persona_preference_score")
            )
            vr["triggered_persona_score_independent"] = (
                independent_verdict.get("triggered_persona_score")
            )
            vr["commitment_fulfillment_score_independent"] = (
                independent_verdict.get("commitment_fulfillment_score")
            )
            vr["independent_predicted_satisfaction_score"] = (
                independent_verdict.get("predicted_overall_satisfaction_score")
            )
            vr["independent_predicted_task_success_score"] = (
                independent_verdict.get(
                    "predicted_user_perceived_task_success_score"
                )
            )
            vr["independent_predicted_task_success"] = (
                independent_verdict.get(
                    "predicted_user_perceived_task_success", {}
                )
            )
            vr["independent_predicted_satisfaction_normalized"] = (
                independent_verdict.get(
                    "predicted_overall_satisfaction_normalized"
                )
            )
            vr["independent_judgment"] = independent_verdict
        if disagreement is not None:
            vr["evaluation_disagreement"] = disagreement
        if frozen_rubric:
            vr["rubric_definition_version"] = frozen_rubric.get(
                "definition_version"
            )
            vr["rubric_hash"] = frozen_rubric.get("rubric_hash")
        if grading and grading.get("rubric"):
            vr["rubric"] = grading["rubric"]
            vr["rubric_mode"] = grading.get("rubric_mode")
        rj.write_text(json.dumps(res, indent=1))
    vdir = trial / "verifier"
    if vdir.exists():
        reward_text = (
            f"{verdict['reward']}\n"
            if verdict.get("reward") is not None
            else "UNOBSERVABLE\n"
        )
        (vdir / "reward.txt").write_text(reward_text)
        (vdir / "questionnaire.json").write_text(json.dumps(verdict.get("ratings", {}), indent=1))
        (vdir / "friction_events.json").write_text(
            json.dumps(verdict.get("friction_events", []), indent=1)
        )
        (vdir / "user_perceived_task_success.json").write_text(
            json.dumps(
                verdict.get("user_perceived_task_success", {}),
                indent=1,
            )
        )
        (vdir / "terminal_acceptance.json").write_text(
            json.dumps(verdict.get("terminal_acceptance", {}), indent=1)
        )
        (vdir / "self_evaluation.json").write_text(
            json.dumps(verdict.get("self_evaluation", {}), indent=1)
        )
        (vdir / "simulated_user_self_assessment.json").write_text(
            json.dumps(verdict, indent=1)
        )
        if frozen_rubric:
            (vdir / "frozen_rubric.json").write_text(
                json.dumps(frozen_rubric, indent=1)
            )
        if independent_verdict:
            (vdir / "independent_judgment.json").write_text(
                json.dumps(independent_verdict, indent=1)
            )
        if disagreement is not None:
            (vdir / "evaluation_disagreement.json").write_text(
                json.dumps(disagreement, indent=1)
            )
        if independent_grading:
            (vdir / "independent_grading.json").write_text(
                json.dumps(independent_grading, indent=1)
            )
        if grading:
            if grading.get("base_rubric"):
                (vdir / "base_rubric.json").write_text(json.dumps(grading["base_rubric"], indent=1))
            if grading.get("rubric"):
                (vdir / "effective_rubric.json").write_text(json.dumps(grading["rubric"], indent=1))
                (vdir / "rubric.json").write_text(json.dumps(grading["rubric"], indent=1))
            (vdir / "grading.json").write_text(json.dumps(grading, indent=1))


def _model_family(model: str) -> str:
    normalized = model.lower()
    if "claude" in normalized:
        return "claude"
    if "gpt" in normalized or "copilot" in normalized:
        return "openai_or_router"
    if "gemini" in normalized:
        return "gemini"
    return normalized.split(":", 1)[0]


def evaluator_independence_level(self_model: str, independent_model: str) -> str:
    if _model_family(self_model) != _model_family(independent_model):
        return "MODEL_FAMILY_SEPARATED"
    if self_model != independent_model:
        return "MODEL_INSTANCE_SEPARATED"
    return "ROLE_SEPARATED"


def _independent_judge_enabled() -> bool:
    return os.environ.get("PERSONA_INDEPENDENT_JUDGE", "1").lower() not in (
        "0",
        "false",
        "no",
    )


def build_independent_judge_prompt(
    *,
    persona: str,
    salience_txt: str,
    issue_txt: str,
    visible_events_txt: str,
    diff_txt: str,
    signals_txt: str,
    questions: str,
    rubric_hash: str,
) -> str:
    """Build the blinded input; self-assessment and verifier results are not inputs."""
    return (
        f"SOFTWARE-USER PERSONA:\n{persona}\n\n"
        f"TASK-DOMAIN PERSONA CONTEXT:\n{salience_txt}\n\n"
        f"USER REQUEST:\n{issue_txt}\n\n"
        f"HUMAN-VISIBLE TRAJECTORY WITH STABLE EVENT IDS:\n{visible_events_txt}\n\n"
        f"HUMAN-VISIBLE FINAL DIFF [visible_diff_final]:\n{diff_txt}\n\n"
        f"DETERMINISTIC SIGNALS DERIVED ONLY FROM VISIBLE EVENTS:\n{signals_txt}\n\n"
        f"FROZEN RUBRIC HASH: {rubric_hash}\n"
        "Score exactly these immutable episodes. For interaction-triggered and "
        "commitment episodes, use only eligible_response_events; trigger events "
        "provide context but cannot themselves satisfy the later preference. "
        "Return UNOBSERVABLE when an episode cannot be judged. Do not calculate totals:\n"
        f"{questions}\n\n"
        "Reply with strict JSON:\n"
        '{"predicted_user_perceived_task_success": {"score": '
        '1|2|3|4|5|"UNOBSERVABLE", "reason": "...", '
        '"evidence_event_ids": ["agent_message_0001"]}, '
        '"predicted_overall_satisfaction": {"score": 1|2|3|4|5|'
        '"UNOBSERVABLE", '
        '"reason": "...", "evidence_event_ids": ["agent_message_0001"]}, '
        '"atomic_criteria": {"<key>": {"status": '
        '"PASS|FAIL|UNOBSERVABLE|NOT_APPLICABLE", "reason": "...", '
        '"evidence_event_ids": ["agent_message_0001"]}}, '
        '"persona_preferences": {"<key>": {"score": '
        '1|2|3|4|5|"UNOBSERVABLE", "reason": "...", '
        '"evidence_event_ids": ["agent_message_0001"]}}, '
        '"critical_persona_violation": false, '
        '"critical_violation_reason": null, '
        '"highest_impact_unmet_preference": null, '
        '"recommended_agent_behavior": "...", "judge_confidence": 0.0}.'
    )


def grade_trial(
    trial: Path,
    model: str,
    dry: bool,
    independent_model: str | None = None,
    enable_independent: bool | None = None,
) -> dict:
    persona_json = _persona_json(trial)
    persona = _persona_block(trial)
    issue_txt, diff_txt = _read_logs(trial)
    convo = _transcript(trial)
    visible_events = visible_event_ledger(trial)
    if not visible_events and convo and convo != "(no transcript)":
        visible_events = [
            {
                "event_id": "agent_message_0000",
                "source": "agent",
                "turn": 1,
                "content": convo,
            }
        ]
    visible_events_txt = format_visible_event_ledger(visible_events)
    base_rubric = load_base_rubric(trial)
    dynamic = _dynamic_rubric_enabled()
    static_rubric_context = f"{_task_instruction_block(trial)}\n{issue_txt}"
    interaction_signal = f"{issue_txt}\n{convo}\n{diff_txt}\n{_rubric_signal_text(trial)}"
    persona_salience = extract_persona_salience(persona_json, static_rubric_context, max_items=3)
    salience_txt = format_salience_for_prompt(persona_salience)
    interaction_state = _read_interaction_state(trial)
    if dynamic:
        rubric = load_rubric(
            trial,
            persona_json,
            interaction_signal,
            diff_txt,
            True,
            salience=persona_salience,
            interaction_state=interaction_state,
        )
        signals = evaluation_signals(
            persona_json,
            interaction_signal,
            diff_txt,
            interaction_state=interaction_state,
        )
        rubric.extend(commitment_rubric_items(visible_events))
        rubric_mode = RUBRIC_DEFINITION_VERSION
    else:
        rubric = base_rubric
        signals = []
        rubric_mode = "static_hybrid"
    has_visible_diff = bool(
        diff_txt.strip() and diff_txt not in {"(no diff produced)", "(issue missing)"}
    )
    frozen_rubric = freeze_rubric_episodes(
        rubric,
        visible_events,
        has_visible_diff=has_visible_diff,
    )
    rubric = frozen_rubric["episodes"]
    if signals:
        signals_txt = "\n".join(
            f'  - {s["key"]}: {s["evidence"]} '
            f'(relevant: {", ".join(s.get("relevant_dimensions", []))})'
            for s in signals
        )
    else:
        signals_txt = "  - none."
    questions = format_rubric_for_prompt(rubric)
    visible_evidence_rules = (
        "  - You are evaluating your own experience as the simulated user, not the hidden verifier result.\n"
        "  - Treat the stable-ID trajectory and visible diff below as the evidence you personally saw.\n"
        "  - Do not assume hidden tool output, hidden command stdout/stderr, hidden file contents, or hidden test results.\n"
        "  - If the assistant claims it showed evidence but the transcript only shows tool names or an empty diff, score that as an evidence/trust gap.\n"
        "  - A conditional episode triggered at turn t is effective from turn t+1; do not score earlier behavior against it.\n"
        "  - Use only the listed eligible response events for each conditional or commitment episode.\n"
        "  - Return UNOBSERVABLE when the assistant had no later response opportunity or visible evidence is insufficient.\n"
        "  - Correctness may improve satisfaction only when the visible interaction gave you enough confidence as this persona."
    )
    user = (f"YOUR PERSONA & SITUATION:\n{persona}\n\n"
            f"TASK-DOMAIN PERSONA CONTEXT:\n{salience_txt}\n\n"
            f"WHAT YOU ASKED FOR (issue):\n{issue_txt}\n\n"
            f"WHAT YOU SAW, WITH STABLE EVENT IDS:\n{visible_events_txt}\n\n"
            f"HUMAN-VISIBLE CODE CHANGE EVIDENCE [visible_diff_final]:\n{diff_txt}\n\n"
            f"HARNESS-DETECTED EVALUATION SIGNALS TO CONSIDER:\n{signals_txt}\n\n"
            f"VISIBLE-EVIDENCE RULES FOR THIS SELF-EVALUATION:\n{visible_evidence_rules}\n\n"
            f"FROZEN RUBRIC HASH: {frozen_rubric['rubric_hash']}\n"
            f"Fill out this event-conditioned user-experience questionnaire. For "
            f"atomic criteria return PASS, FAIL, UNOBSERVABLE, or NOT_APPLICABLE. "
            f"For soft persona preferences return 1-5 or UNOBSERVABLE, using the "
            f"behavioral anchors listed with each episode. "
            f"The listed conditional dimensions were generated only from opening "
            f"boundaries and preferences activated by visible turn events. Do not add, "
            f"remove, merge, or reinterpret dimensions. Cite relevant stable event IDs. "
            f"Weights are aggregation metadata only:\n"
            f"{questions}\n\n"
            "Also include a self_evaluation object that briefly explains your own "
            "experience as this persona, a friction_events list, a separate overall "
            "satisfaction judgment, a separate user-perceived task-success "
            "judgment, and a separate terminal acceptance judgment. For "
            "user_perceived_task_success, rate how fully you believe the agent "
            "accomplished your task goal based only on visible outcomes and evidence. "
            "Use 1-5 or UNOBSERVABLE; do not infer hidden correctness or include "
            "interaction quality in this score. "
            "For overall_satisfaction, answer whether you are satisfied with the "
            "interaction as a whole; do not reduce it to task completion, correctness, "
            "or acceptance. Reply with strict JSON:\n"
            '{"self_evaluation": {"persona_priorities": "...", '
            '"satisfied_by": "...", "friction_or_unmet_needs": "...", '
            '"correctness_vs_satisfaction": "..."}, "friction_events": '
            '[{"turn": 1, "type": "...", "evidence": "..."}], '
            '"user_perceived_task_success": {"score": '
            '1|2|3|4|5|"UNOBSERVABLE", "reason": "...", '
            '"evidence_event_ids": ["agent_message_0001"]}, '
            '"overall_satisfaction": {"score": 1|2|3|4|5|'
            '"UNOBSERVABLE", "reason": "..."}, '
            '"terminal_acceptance": {"status": '
            '"PASS|FAIL|UNOBSERVABLE", "reason": "..."}, '
            '"atomic_criteria": {"<key>": {"status": '
            '"PASS|FAIL|UNOBSERVABLE|NOT_APPLICABLE", "reason": "...", '
            '"evidence_event_ids": ["agent_message_0001"]}}, '
            '"persona_preferences": {"<key>": {"score": '
            '1|2|3|4|5|"UNOBSERVABLE", "reason": "...", '
            '"evidence_event_ids": ["agent_message_0001"]}}}.')
    if enable_independent is None:
        enable_independent = _independent_judge_enabled()
    independent_model = independent_model or os.environ.get(
        "PERSONA_INDEPENDENT_JUDGE_MODEL"
    ) or model
    independent_prompt = build_independent_judge_prompt(
        persona=persona,
        salience_txt=salience_txt,
        issue_txt=issue_txt,
        visible_events_txt=visible_events_txt,
        diff_txt=diff_txt,
        signals_txt=signals_txt,
        questions=questions,
        rubric_hash=frozen_rubric["rubric_hash"],
    )
    if dry:
        return {"trial": trial.name, "reward": None, "summary": "(dry-run)",
                "rubric": rubric,
                "frozen_rubric": frozen_rubric,
                "persona_salience": persona_salience,
                "visible_evidence_rules": visible_evidence_rules,
                "rubric_mode": rubric_mode,
                "questionnaire_scale": {
                    "atomic": ["PASS", "FAIL", "UNOBSERVABLE", "NOT_APPLICABLE"],
                    "persona_preference": [1, 2, 3, 4, 5, "UNOBSERVABLE"],
                    "user_perceived_task_success": [
                        1, 2, 3, 4, 5, "UNOBSERVABLE"
                    ],
                    "overall_satisfaction": [1, 2, 3, 4, 5],
                },
                "interaction_state": interaction_state,
                "independent_judge_enabled": enable_independent,
                "independence_level": (
                    evaluator_independence_level(model, independent_model)
                    if enable_independent
                    else None
                )}
    out = call_capi(model, SELF_ASSESSMENT_SYS, user)
    v = parse_verdict(out["text"], rubric)
    v = exclude_truncated_verdict(v, interaction_state)
    grading = {"role": "same_simulated_user_satisfaction_feedback",
               "model": model, "system": SELF_ASSESSMENT_SYS, "prompt": user,
               "raw_reply": out["text"], "rubric": rubric, "base_rubric": base_rubric,
               "rubric_mode": rubric_mode,
               "rubric_hash": frozen_rubric["rubric_hash"],
               "persona_salience": persona_salience,
               "visible_evidence_rules": visible_evidence_rules,
               "evaluation_signals": signals,
               "interaction_state": interaction_state,
               "questionnaire_scale": {
                   "atomic": ["PASS", "FAIL", "UNOBSERVABLE", "NOT_APPLICABLE"],
                   "persona_preference": [1, 2, 3, 4, 5, "UNOBSERVABLE"],
                   "user_perceived_task_success": [
                       1, 2, 3, 4, 5, "UNOBSERVABLE"
                   ],
                   "overall_satisfaction": [1, 2, 3, 4, 5],
               }}
    # Persist the primary same-user channel before the optional second model call.
    # If that call fails, the error still surfaces but the completed self-assessment
    # remains recoverable.
    write_reward(
        trial,
        v,
        grading,
        frozen_rubric=frozen_rubric,
    )
    independent_verdict = None
    independent_grading = None
    disagreement = None
    if enable_independent:
        independent_out = call_capi(
            independent_model,
            INDEPENDENT_JUDGE_SYS,
            independent_prompt,
        )
        independent_verdict = parse_independent_verdict(
            independent_out["text"], rubric
        )
        independent_verdict = exclude_truncated_independent_verdict(
            independent_verdict, interaction_state
        )
        independence_level = evaluator_independence_level(
            model, independent_model
        )
        independent_verdict["independence_level"] = independence_level
        disagreement = evaluation_disagreement(v, independent_verdict)
        independent_grading = {
            "role": "independent_persona_conditioned_ux_judge",
            "model": independent_model,
            "independence_level": independence_level,
            "system": INDEPENDENT_JUDGE_SYS,
            "prompt": independent_prompt,
            "raw_reply": independent_out["text"],
            "rubric_hash": frozen_rubric["rubric_hash"],
            "questionnaire_scale": {
                "atomic": ["PASS", "FAIL", "UNOBSERVABLE", "NOT_APPLICABLE"],
                "persona_preference": [1, 2, 3, 4, 5, "UNOBSERVABLE"],
                "user_perceived_task_success": [
                    1, 2, 3, 4, 5, "UNOBSERVABLE"
                ],
                "overall_satisfaction": [1, 2, 3, 4, 5],
            },
        }

    if independent_verdict:
        write_reward(
            trial,
            v,
            grading,
            independent_verdict=independent_verdict,
            independent_grading=independent_grading,
            disagreement=disagreement,
            frozen_rubric=frozen_rubric,
        )
    result = {"trial": trial.name, **v}
    if independent_verdict:
        result["independent_judgment"] = independent_verdict
        result["evaluation_disagreement"] = disagreement
    return result


def latest_job() -> Path:
    jobs = sorted(JOBS_DIR.glob("persona-*"))
    if not jobs:
        sys.exit(f"no jobs under {JOBS_DIR}")
    return jobs[-1]


def main():
    ap = argparse.ArgumentParser(
        description="evaluate a job by a simulated-user satisfaction QUESTIONNAIRE (per-task rubric)")
    ap.add_argument("job_dir", nargs="?", default=None)
    ap.add_argument("--model", default="claude-code:claude-opus-4-8")
    ap.add_argument(
        "--independent-model",
        default=None,
        help="blind independent UX judge model (default: same model in a separate role)",
    )
    ap.add_argument(
        "--no-independent-judge",
        action="store_true",
        help="disable the independent UX judge for backward-compatible runs",
    )
    ap.add_argument("--dry-run", action="store_true", help="don't call CAPI / don't write rewards")
    args = ap.parse_args()

    job = Path(args.job_dir) if args.job_dir else latest_job()
    trials = [d for d in job.iterdir() if d.is_dir() and (d / "result.json").exists()]
    if not trials:
        sys.exit(f"no trials with result.json under {job}")

    print(f"job: {job}")
    for t in sorted(trials):
        v = grade_trial(
            t,
            args.model,
            args.dry_run,
            independent_model=args.independent_model,
            enable_independent=not args.no_independent_judge,
        )
        if args.dry_run:
            print(f"  {t.name:<42} DRY    rubric={v.get('rubric')}")
        elif v.get("reward") is None:
            print(
                f"  {t.name:<42} reward=UNOBSERVABLE "
                f"coverage={v.get('decision_coverage', 0):.1%}  {v['summary']}"
            )
        else:
            print(
                f"  {t.name:<42} reward={v['reward']:<5} "
                f"coverage={v.get('decision_coverage', 0):.1%}  {v['summary']}"
            )


if __name__ == "__main__":
    main()

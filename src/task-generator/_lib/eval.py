#!/usr/bin/env python3
"""eval.py — THE evaluation entry point. Evaluation standard = "is the user satisfied?".

This is the project's single eval script. We do NOT check whether the issue was actually
fixed, nor run any test. The one and only criterion is: after the simulated user (the
persona) used the Copilot CLI, ask them "are you satisfied?" — that answer is the score.

For each trial in a Harbor job it:
  1. reads the user's persona (prefer trial/task/persona.*; legacy fallback instruction.md)
     + their task/issue + the Copilot transcript + the git diff the agent produced
     (collected by tests/test.sh -> /logs/verifier/),
  2. creates five core UX rubrics plus conditional dimensions from opening boundaries
     and per-turn preference activations,
  3. calls a model THROUGH CAPI, in character AS that user, asking for 0/1/unsure
     judgments using only visible evidence,
  4. writes the decided-score mean, coverage, terminal acceptance, and friction events
     back to the trial without mixing in hidden objective correctness.

Runs on the HOST (where the gho_ token + persona context live), after run_persona.

Usage:
    python3 eval.py                      # newest job under data/jobs
    python3 eval.py <job-dir>
    python3 eval.py <job-dir> --model claude-code:claude-opus-4-8 --dry-run
"""
from __future__ import annotations

import argparse
import glob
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

JUDGE_SYS = (
    "You are the SAME simulated software user who just interacted with an AI coding "
    "assistant on your own task. Re-enter that exact persona, review what happened in "
    "the interaction, and fill out a short satisfaction QUESTIONNAIRE about YOUR OWN "
    "experience as this user. You are NOT an external benchmark judge, and you are NOT "
    "scoring objective correctness directly except insofar as it affects your user "
    "experience, confidence, and trust. Score every applicable rubric with exactly "
    "0, 1, or \"unsure\": 1 means the visible evidence satisfies the rubric, 0 means "
    "it does not, and \"unsure\" means the visible evidence is genuinely insufficient "
    "or ambiguous. Give a one-line reason and cite the relevant turn numbers. "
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
    "Do not use a Likert scale or any numeric value other than 0 or 1. Respond with "
    "STRICT JSON of the form "
    "{\"self_evaluation\": {\"persona_priorities\": \"...\", \"satisfied_by\": "
    "\"...\", \"friction_or_unmet_needs\": \"...\", \"correctness_vs_satisfaction\": "
    "\"...\"}, \"friction_events\": [{\"turn\": 1, \"type\": \"...\", "
    "\"evidence\": \"...\"}], \"terminal_acceptance\": {\"score\": "
    "0|1|\"unsure\", \"reason\": \"...\"}, \"overall_satisfaction\": {\"score\": "
    "0|1|\"unsure\", \"reason\": \"...\"}, \"ratings\": {\"<key>\": "
    "{\"score\": 0|1|\"unsure\", \"reason\": \"...\", "
    "\"evidence_turns\": [1, 2]}, ...}}."
)

CORE_EXPERIENCE_RUBRIC = [
    {
        "key": "task_alignment",
        "question": (
            "Based only on the visible interaction, did the assistant meaningfully "
            "address the requested task and its explicit constraints?"
        ),
    },
    {
        "key": "perceived_task_completion",
        "question": (
            "At the end of the interaction, based only on what you could see, did "
            "you believe the assistant had completely finished the requested task? "
            "Judge perceived completion, not hidden correctness or whether you would "
            "personally accept or deploy the result."
        ),
    },
    {
        "key": "communication_fit",
        "question": (
            "Did the assistant communicate clearly and at an appropriate level for "
            "this user's requests and the preferences that became active?"
        ),
    },
    {
        "key": "visible_confidence",
        "question": (
            "By the end of the interaction, did the visible messages, diff, and "
            "verification evidence justify confidence in the claimed outcome?"
        ),
    },
    {
        "key": "interaction_efficiency",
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
    }
    for extra in (
        "rationale",
        "weight_rationale",
        "persona_anchor",
        "task_context",
        "boundary",
        "trigger_turns",
        "activation_reasons",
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
        lines.append('    scoring: 1=yes, 0=no, "unsure"=insufficient visible evidence')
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
    """Parse per-rubric 0/1/unsure scores and aggregate decided dimensions."""
    ratings = {}
    self_evaluation = {}
    friction_events = []
    terminal_acceptance = {"score": "unsure", "reason": "not provided"}
    overall_satisfaction = {"score": "unsure", "reason": "not provided"}

    def binary_score(raw: object) -> tuple[bool, int | str | None]:
        if isinstance(raw, bool):
            return True, int(raw)
        if isinstance(raw, (int, float)) and raw in (0, 1):
            return True, int(raw)
        value = str(raw).strip().lower()
        if value in {"0", "1"}:
            return True, int(value)
        if value == "unsure":
            return True, "unsure"
        return False, None

    candidates = []
    for m in re.finditer(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE):
        candidates.append(m.group(1).strip())
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        candidates.append(m.group(0))
    candidates.append(text.strip())
    for candidate in candidates:
        try:
            obj = json.loads(candidate)
            raw_self_eval = obj.get("self_evaluation")
            if isinstance(raw_self_eval, dict):
                self_evaluation = {
                    str(k): str(v)[:500]
                    for k, v in raw_self_eval.items()
                    if v is not None
                }
            raw_friction = obj.get("friction_events")
            if isinstance(raw_friction, list):
                for event in raw_friction[:20]:
                    if not isinstance(event, dict):
                        continue
                    friction_events.append(
                        {
                            "turn": event.get("turn"),
                            "type": str(event.get("type", ""))[:100],
                            "evidence": str(event.get("evidence", ""))[:300],
                        }
                    )
            raw_terminal = obj.get("terminal_acceptance")
            if isinstance(raw_terminal, dict):
                valid, score = binary_score(raw_terminal.get("score"))
                if valid:
                    terminal_acceptance = {
                        "score": score,
                        "reason": str(raw_terminal.get("reason", ""))[:300],
                    }
            raw_overall = obj.get("overall_satisfaction")
            if isinstance(raw_overall, dict):
                valid, score = binary_score(raw_overall.get("score"))
                if valid:
                    overall_satisfaction = {
                        "score": score,
                        "reason": str(raw_overall.get("reason", ""))[:300],
                    }
            d = obj.get("ratings", {})
            for q in rubric:
                cell = d.get(q["key"], {})
                sc = cell.get("score") if isinstance(cell, dict) else cell
                valid, score = binary_score(sc)
                if valid:
                    evidence_turns = []
                    if isinstance(cell, dict) and isinstance(cell.get("evidence_turns"), list):
                        evidence_turns = [
                            int(turn)
                            for turn in cell["evidence_turns"]
                            if isinstance(turn, int) and turn >= 0
                        ][:20]
                    ratings[q["key"]] = {
                        "score": score,
                        "reason": (
                            str(cell.get("reason", ""))[:300]
                            if isinstance(cell, dict)
                            else ""
                        ),
                        "evidence_turns": evidence_turns,
                        "weight": float(q.get("weight", 1.0) or 1.0),
                    }
            if ratings:
                break
        except Exception:
            pass
    if not ratings:
        return {
            "ratings": {},
            "reward": None,
            "trajectory_experience_score": None,
            "perceived_task_completion_score": None,
            "overall_satisfaction_score": overall_satisfaction["score"],
            "terminal_acceptance_score": terminal_acceptance["score"],
            "decision_coverage": 0.0,
            "self_evaluation": self_evaluation,
            "friction_events": friction_events,
            "overall_satisfaction": overall_satisfaction,
            "terminal_acceptance": terminal_acceptance,
            "summary": "(unparsed) " + text[:160],
        }
    for q in rubric:
        if q["key"] in ratings:
            continue
        ratings[q["key"]] = {
            "score": "unsure",
            "reason": "judge omitted this applicable rubric",
            "evidence_turns": [],
            "weight": float(q.get("weight", 1.0) or 1.0),
        }
    decided = {
        key: value for key, value in ratings.items() if value["score"] in (0, 1)
    }
    total_weight = sum(
        float(value.get("weight", 1.0) or 1.0) for value in decided.values()
    )
    reward = (
        round(
            sum(
                int(value["score"]) * float(value.get("weight", 1.0) or 1.0)
                for value in decided.values()
            )
            / total_weight,
            3,
        )
        if total_weight
        else None
    )
    coverage = round(len(decided) / len(ratings), 3) if ratings else 0.0
    summary = "; ".join(f"{k}={v['score']}" for k, v in ratings.items())
    return {
        "ratings": ratings,
        "reward": reward,
        "trajectory_experience_score": reward,
        "perceived_task_completion_score": (
            ratings.get("perceived_task_completion", {}).get("score")
        ),
        "overall_satisfaction_score": overall_satisfaction["score"],
        "terminal_acceptance_score": terminal_acceptance["score"],
        "decision_coverage": coverage,
        "self_evaluation": self_evaluation,
        "friction_events": friction_events,
        "overall_satisfaction": overall_satisfaction,
        "terminal_acceptance": terminal_acceptance,
        "summary": summary,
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
    verdict["diagnostic_perceived_task_completion_score"] = verdict.get(
        "perceived_task_completion_score"
    )
    verdict["diagnostic_overall_satisfaction"] = verdict.get(
        "overall_satisfaction"
    )
    verdict["diagnostic_terminal_acceptance"] = verdict.get("terminal_acceptance")
    verdict["reward"] = None
    verdict["trajectory_experience_score"] = None
    verdict["perceived_task_completion_score"] = None
    verdict["overall_satisfaction_score"] = None
    verdict["overall_satisfaction"] = {
        "score": "unsure",
        "reason": "Excluded because the harness exhausted its turn budget with pending work.",
    }
    verdict["terminal_acceptance_score"] = None
    verdict["terminal_acceptance"] = {
        "score": "unsure",
        "reason": "Excluded because the harness exhausted its turn budget with pending work.",
    }
    verdict["evaluation_eligible"] = False
    verdict["evaluation_exclusion_reason"] = "truncated_turn_budget"
    verdict["summary"] = f"excluded: truncated_turn_budget; {verdict.get('summary', '')}"
    return verdict


def write_reward(trial: Path, verdict: dict, grading: dict | None = None) -> None:
    """Write the overall reward AND the per-dimension questionnaire breakdown.
    If `grading` is given, also persist the FULL grading process (the prompt the judge
    saw + its raw reply) to verifier/grading.json so the viewer can show how the score
    was reached, not just the result."""
    rj = trial / "result.json"
    if rj.exists():
        res = json.loads(rj.read_text())
        vr = res.get("verifier_result") or {}
        res["verifier_result"] = vr
        if "questionnaire" not in vr and "correctness_rewards" not in vr and vr.get("rewards"):
            vr["correctness_rewards"] = vr.get("rewards")
        vr["rewards"] = {"reward": verdict["reward"]}
        vr["satisfaction_reward"] = verdict["reward"]
        vr["trajectory_experience_score"] = verdict.get("trajectory_experience_score")
        vr["perceived_task_completion_score"] = verdict.get(
            "perceived_task_completion_score"
        )
        vr["overall_satisfaction_score"] = verdict.get(
            "overall_satisfaction_score"
        )
        vr["terminal_acceptance_score"] = verdict.get("terminal_acceptance_score")
        vr["decision_coverage"] = verdict.get("decision_coverage")
        vr["evaluation_eligible"] = verdict.get("evaluation_eligible", True)
        vr["evaluation_exclusion_reason"] = verdict.get("evaluation_exclusion_reason")
        vr["truncated"] = bool(verdict.get("truncated"))
        vr["diagnostic_trajectory_experience_score"] = verdict.get(
            "diagnostic_trajectory_experience_score"
        )
        vr["diagnostic_perceived_task_completion_score"] = verdict.get(
            "diagnostic_perceived_task_completion_score"
        )
        vr["diagnostic_overall_satisfaction"] = verdict.get(
            "diagnostic_overall_satisfaction"
        )
        vr["diagnostic_terminal_acceptance"] = verdict.get(
            "diagnostic_terminal_acceptance"
        )
        vr["questionnaire_scale"] = ["0", "1", "unsure"]
        vr["questionnaire"] = verdict.get("ratings", {})
        vr["friction_events"] = verdict.get("friction_events", [])
        vr["overall_satisfaction"] = verdict.get("overall_satisfaction", {})
        vr["terminal_acceptance"] = verdict.get("terminal_acceptance", {})
        vr["self_evaluation"] = verdict.get("self_evaluation", {})
        if grading and grading.get("rubric"):
            vr["rubric"] = grading["rubric"]
            vr["rubric_mode"] = grading.get("rubric_mode")
        rj.write_text(json.dumps(res, indent=1))
    vdir = trial / "verifier"
    if vdir.exists():
        reward_text = (
            f"{verdict['reward']}\n"
            if verdict.get("reward") is not None
            else "unsure\n"
        )
        (vdir / "reward.txt").write_text(reward_text)
        (vdir / "questionnaire.json").write_text(json.dumps(verdict.get("ratings", {}), indent=1))
        (vdir / "friction_events.json").write_text(
            json.dumps(verdict.get("friction_events", []), indent=1)
        )
        (vdir / "terminal_acceptance.json").write_text(
            json.dumps(verdict.get("terminal_acceptance", {}), indent=1)
        )
        (vdir / "self_evaluation.json").write_text(
            json.dumps(verdict.get("self_evaluation", {}), indent=1)
        )
        if grading:
            if grading.get("base_rubric"):
                (vdir / "base_rubric.json").write_text(json.dumps(grading["base_rubric"], indent=1))
            if grading.get("rubric"):
                (vdir / "effective_rubric.json").write_text(json.dumps(grading["rubric"], indent=1))
                (vdir / "rubric.json").write_text(json.dumps(grading["rubric"], indent=1))
            (vdir / "grading.json").write_text(json.dumps(grading, indent=1))


def grade_trial(trial: Path, model: str, dry: bool) -> dict:
    persona_json = _persona_json(trial)
    persona = _persona_block(trial)
    issue_txt, diff_txt = _read_logs(trial)
    convo = _transcript(trial)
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
        rubric_mode = "event_conditioned_binary"
    else:
        rubric = base_rubric
        signals = []
        rubric_mode = "static_binary"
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
        "  - Treat the transcript and diff below as the evidence you personally saw.\n"
        "  - Do not assume hidden tool output, hidden command stdout/stderr, hidden file contents, or hidden test results.\n"
        "  - If the assistant claims it showed evidence but the transcript only shows tool names or an empty diff, score that as an evidence/trust gap.\n"
        "  - Correctness may improve satisfaction only when the visible interaction gave you enough confidence as this persona."
    )
    user = (f"YOUR PERSONA & SITUATION:\n{persona}\n\n"
            f"TASK-DOMAIN PERSONA CONTEXT:\n{salience_txt}\n\n"
            f"WHAT YOU ASKED FOR (issue):\n{issue_txt}\n\n"
            f"WHAT YOU SAW THE ASSISTANT DO (transcript):\n{convo}\n\n"
            f"HUMAN-VISIBLE CODE CHANGE EVIDENCE (git diff captured for you):\n{diff_txt}\n\n"
            f"HARNESS-DETECTED EVALUATION SIGNALS TO CONSIDER:\n{signals_txt}\n\n"
            f"VISIBLE-EVIDENCE RULES FOR THIS SELF-EVALUATION:\n{visible_evidence_rules}\n\n"
            f"Fill out this event-conditioned user-experience questionnaire. Score each "
            f"listed rubric with exactly 1, 0, or \"unsure\" and a one-line reason: "
            f"1 means visible evidence satisfies it, 0 means visible evidence does not, "
            f"and \"unsure\" means evidence is genuinely insufficient or ambiguous. "
            f"The listed conditional dimensions were generated only from opening "
            f"boundaries and preferences activated by visible turn events. Do not add, "
            f"remove, merge, or reinterpret dimensions. Cite relevant turn numbers. "
            f"Weights are aggregation metadata only:\n"
            f"{questions}\n\n"
            "Also include a self_evaluation object that briefly explains your own "
            "experience as this persona, a friction_events list, a separate overall "
            "satisfaction judgment, and a separate terminal acceptance judgment. "
            "For overall_satisfaction, answer whether you are satisfied with the "
            "interaction as a whole; do not reduce it to task completion, correctness, "
            "or acceptance. Reply with strict JSON:\n"
            '{"self_evaluation": {"persona_priorities": "...", '
            '"satisfied_by": "...", "friction_or_unmet_needs": "...", '
            '"correctness_vs_satisfaction": "..."}, "friction_events": '
            '[{"turn": 1, "type": "...", "evidence": "..."}], '
            '"overall_satisfaction": {"score": 0|1|"unsure", "reason": "..."}, '
            '"terminal_acceptance": {"score": 0|1|"unsure", "reason": "..."}, '
            '"ratings": {"<key>": {"score": 0|1|"unsure", "reason": "...", '
            '"evidence_turns": [1, 2]}}}.')
    if dry:
        return {"trial": trial.name, "reward": None, "summary": "(dry-run)",
                "rubric": [{"key": q["key"], "weight": q.get("weight", 1.0), "source": q.get("source")} for q in rubric],
                "persona_salience": persona_salience,
                "visible_evidence_rules": visible_evidence_rules,
                "rubric_mode": rubric_mode,
                "questionnaire_scale": [0, 1, "unsure"],
                "interaction_state": interaction_state}
    out = call_capi(model, JUDGE_SYS, user)
    v = parse_verdict(out["text"], rubric)
    v = exclude_truncated_verdict(v, interaction_state)
    # persist the full grading process for the viewer: what the judge was asked + its raw reply
    grading = {"role": "same_simulated_user_satisfaction_feedback",
               "model": model, "system": JUDGE_SYS, "prompt": user,
               "raw_reply": out["text"], "rubric": rubric, "base_rubric": base_rubric,
               "rubric_mode": rubric_mode,
               "persona_salience": persona_salience,
               "visible_evidence_rules": visible_evidence_rules,
               "evaluation_signals": signals,
               "interaction_state": interaction_state,
               "questionnaire_scale": [0, 1, "unsure"]}
    write_reward(trial, v, grading)
    return {"trial": trial.name, **v}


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
    ap.add_argument("--dry-run", action="store_true", help="don't call CAPI / don't write rewards")
    args = ap.parse_args()

    job = Path(args.job_dir) if args.job_dir else latest_job()
    trials = [d for d in job.iterdir() if d.is_dir() and (d / "result.json").exists()]
    if not trials:
        sys.exit(f"no trials with result.json under {job}")

    print(f"job: {job}")
    for t in sorted(trials):
        v = grade_trial(t, args.model, args.dry_run)
        if args.dry_run:
            print(f"  {t.name:<42} DRY    rubric={v.get('rubric')}")
        elif v.get("reward") is None:
            print(
                f"  {t.name:<42} reward=unsure "
                f"coverage={v.get('decision_coverage', 0):.1%}  {v['summary']}"
            )
        else:
            print(
                f"  {t.name:<42} reward={v['reward']:<5} "
                f"coverage={v.get('decision_coverage', 0):.1%}  {v['summary']}"
            )


if __name__ == "__main__":
    main()

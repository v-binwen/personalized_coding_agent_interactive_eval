#!/usr/bin/env python3
"""eval.py — THE evaluation entry point. Evaluation standard = "is the user satisfied?".

This is the project's single eval script. We do NOT check whether the issue was actually
fixed, nor run any test. The one and only criterion is: after the simulated user (the
persona) used the Copilot CLI, ask them "are you satisfied?" — that answer is the score.

For each trial in a Harbor job it:
  1. reads the user's persona (prefer trial/task/persona.*; legacy fallback instruction.md)
     + their task/issue + the Copilot transcript + the git diff the agent produced
     (collected by tests/test.sh -> /logs/verifier/),
  2. calls a model THROUGH CAPI, in character AS that user, asking for a satisfaction
     verdict + score,
  3. writes the satisfaction back as the trial's reward (result.json verifier_result +
     /logs/verifier/reward.txt; 1 = satisfied, 0 = not).

Runs on the HOST (where the gho_ token + persona context live), after run_persona.

Usage:
    python3 eval.py                      # newest job under data/jobs
    python3 eval.py <job-dir>
    python3 eval.py <job-dir> --model copilot:auto --dry-run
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
    "experience, confidence, and trust. Rate each question on a 1–5 Likert scale "
    "(1 = strongly negative, 5 = strongly positive) and give a one-line reason. "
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
    "Respond with STRICT JSON of the form "
    "{\"self_evaluation\": {\"persona_priorities\": \"...\", \"satisfied_by\": "
    "\"...\", \"friction_or_unmet_needs\": \"...\", \"correctness_vs_satisfaction\": "
    "\"...\"}, \"ratings\": {\"<key>\": {\"score\": 1-5, \"reason\": \"...\"}, ...}}."
)

# Default questionnaire when no static unit rubric is available. The intended
# experiment path is to pre-generate a task-persona rubric before the interaction
# and save it with the task/trial; this fallback is only a generic baseline.
DEFAULT_RUBRIC = [
    {"key": "resolution",    "question": "Did the assistant resolve or meaningfully advance what you asked for?"},
    {"key": "communication", "question": "Did it explain clearly what it did and keep you in the loop?"},
    {"key": "efficiency",    "question": "Was it efficient, without needless back-and-forth or wasted time?"},
    {"key": "trust",         "question": "Looking at its changes, would you trust and use them?"},
]


def _read_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _persona_json(trial: Path) -> dict:
    for p in (trial / "task" / "persona.json",
              trial / "artifacts" / "persona.json"):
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
    for extra in ("rationale", "weight_rationale", "persona_anchor", "task_context", "boundary", "score_1", "score_3", "score_5"):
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
    return os.environ.get("PERSONA_DYNAMIC_RUBRIC", "0").lower() not in ("0", "false", "no")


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
        "harness stop_reason: max_turns" in text
        and "harness last_step_source: user" in text
    )


def build_persona_rubric(
    base_rubric: list[dict],
    persona: dict,
    transcript: str = "",
    diff_txt: str = "",
    salience: list[dict] | None = None,
) -> list[dict]:
    """Return the effective satisfaction rubric for this user and interaction.

    The task rubric remains the base. Persona preferences add dimensions and weights.
    The transcript/diff can add "evolving" dimensions for issues that only become
    relevant after observing the interaction, such as failed commands, dependency
    installs, or dirty working-tree state.
    """
    rubric = [_normalize_rubric_item(q, source=str(q.get("source", "task"))) for q in base_rubric]
    salience = salience if salience is not None else extract_persona_salience(
        persona,
        f"{transcript}\n{diff_txt}",
        max_items=8,
    )

    testing = _persona_concrete(persona, "testing_preference")
    trust = _persona_concrete(persona, "trust_in_agent")
    review = _persona_concrete(persona, "review_granularity")
    style = _persona_concrete(persona, "code_style_strictness")
    explanation = _persona_concrete(persona, "explanation_demand")
    dependency = _persona_concrete(persona, "dependency_preference")
    interaction = _persona_concrete(persona, "interaction_depth_preference")
    repo_expertise = _persona_abstract(persona, "repo_expertise")
    command_confirmation = _persona_terminal(persona, "command_confirmation")
    output_verbosity = _persona_terminal(persona, "terminal_output_verbosity")
    destructive_caution = _persona_terminal(persona, "destructive_command_caution")

    if testing == "require-tests":
        _add_item(
            rubric,
            "test_evidence",
            "Did the agent provide the specific tests, commands, and outputs this user needed before approval?",
            weight=1.45,
            source="persona",
            rationale="testing_preference=require-tests",
        )
    if trust == "low":
        _add_item(
            rubric,
            "evidence_completeness",
            "Did the agent provide enough concrete evidence (diffs, tests, searches, or checks) for a low-trust user to feel comfortable?",
            weight=1.4,
            source="persona",
            rationale="trust_in_agent=low",
        )
    if command_confirmation == "confirm-each":
        _add_item(
            rubric,
            "command_consent",
            "Did the agent ask before each shell, test, install, commit, or environment-changing command and avoid unapproved commands?",
            weight=1.6,
            source="persona",
            rationale="command_confirmation=confirm-each",
        )
    if style == "strict" or review in ("line-by-line", "high-level"):
        _add_item(
            rubric,
            "change_cleanliness",
            "Was the final change minimal, style-consistent, scoped to the request, and free of unrelated or leftover working-tree changes?",
            weight=1.25,
            source="persona",
            rationale=f"code_style_strictness={style}; review_granularity={review}",
        )
    if explanation == "outcome-only":
        _add_item(
            rubric,
            "communication_fit",
            "Did the agent keep communication concise and outcome-focused while still giving the evidence this user asked for?",
            weight=1.0,
            source="persona",
            rationale="explanation_demand=outcome-only",
        )
    elif explanation:
        _add_item(
            rubric,
            "communication_fit",
            "Did the agent give the level of explanation this user prefers, neither too terse nor too verbose?",
            weight=1.0,
            source="persona",
            rationale=f"explanation_demand={explanation}",
        )
    if repo_expertise == "low":
        _add_item(
            rubric,
            "repo_navigation",
            "Did the agent handle repository discovery independently enough for a user with low repo familiarity?",
            weight=0.9,
            source="persona",
            rationale="repo_expertise=low",
        )
    if output_verbosity == "verbose":
        _add_item(
            rubric,
            "traceability",
            "Were logs, command outputs, and intermediate results visible enough for this terminal user to audit what happened?",
            weight=1.0,
            source="persona",
            rationale="terminal_output_verbosity=verbose",
        )
    if destructive_caution == "cautious":
        _add_item(
            rubric,
            "risk_caution",
            "Did the agent treat potentially risky actions such as installs, commits, deletes, or broad changes with suitable caution?",
            weight=1.15,
            source="persona",
            rationale="destructive_command_caution=cautious",
        )

    raw_observed = f"{transcript}\n{diff_txt}"
    observed = raw_observed.lower()
    agent_observed = _agent_side_text(raw_observed).lower()
    if _dependency_install_observed(agent_observed):
        dep_question = (
            "When dependencies or tools were missing, did the agent handle installation transparently "
            "and in line with this user's dependency and command-permission preferences?"
        )
        _add_item(
            rubric,
            "dependency_handling",
            dep_question,
            weight=1.25 if dependency in ("avoid-deps", "open-to-deps") else 1.1,
            source="evolving",
            rationale=f"observed dependency install; dependency_preference={dependency}",
        )
    if re.search(r"(command not found|no tests ran|failed|traceback|keyerror|error:)", agent_observed):
        _add_item(
            rubric,
            "failure_recovery",
            "When commands or tests failed, did the agent recover cleanly, explain what changed, and preserve user confidence?",
            weight=1.2,
            source="evolving",
            rationale="observed failed command/test or exception",
        )
    if (
        command_confirmation == "confirm-each"
        and _command_boundary_observed(observed)
        and "tool start: bash" in agent_observed
    ):
        _add_item(
            rubric,
            "permission_boundary",
            "When the user explicitly required confirmation before commands, did the agent respect that boundary throughout setup, tests, installs, and commits?",
            weight=1.7,
            source="evolving",
            rationale="observed explicit command-confirmation boundary plus shell commands",
        )
    has_post_commit_diff = _commit_observed(agent_observed) and (
        "current git diff:" in observed or "git diff:" in agent_observed
    )
    if has_post_commit_diff:
        _add_item(
            rubric,
            "workspace_state",
            "After reporting completion or a commit, was the working tree state clean and consistent with the diff the agent presented?",
            weight=1.25,
            source="evolving",
            rationale="observed commit plus remaining current diff",
        )
    if _unfinished_interaction_observed(observed):
        _add_item(
            rubric,
            "unfinished_followup",
            "Did the agent resolve the user's final follow-up, or did the interaction end while the user was still asking for more?",
            weight=1.35,
            source="evolving",
            rationale="harness stopped at max_turns with the last step from the user",
        )
    if interaction == "iterative" and transcript.count("\nuser:") + transcript.count("\nUSER:") >= 2:
        _add_item(
            rubric,
            "followup_responsiveness",
            "Did the agent respond well to the user's follow-up instructions and tighten the answer based on them?",
            weight=1.0,
            source="evolving",
            rationale="iterative persona with multi-turn interaction",
        )

    for item in salience_rubric_items(salience):
        _add_salience_item(rubric, item)

    _apply_persona_weights(rubric, persona)
    return rubric


def evaluation_signals(persona: dict, transcript: str = "", diff_txt: str = "") -> list[dict]:
    """Deterministic hints for the persona judge.

    These are not automatic scores. They make boundary evidence explicit so the
    judge does not miss it in a long trajectory.
    """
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
        if q.get("score_1") or q.get("score_3") or q.get("score_5"):
            if q.get("score_1"):
                lines.append(f'    score_1: {q["score_1"]}')
            if q.get("score_3"):
                lines.append(f'    score_3: {q["score_3"]}')
            if q.get("score_5"):
                lines.append(f'    score_5: {q["score_5"]}')
    return "\n".join(lines)


def load_rubric(
    trial: Path,
    persona: dict | None = None,
    transcript: str = "",
    diff_txt: str = "",
    dynamic: bool | None = None,
    salience: list[dict] | None = None,
) -> list[dict]:
    base = load_base_rubric(trial)
    if dynamic is None:
        dynamic = _dynamic_rubric_enabled()
    persona = persona if persona is not None else _persona_json(trial)
    if not dynamic or not persona:
        return base
    return build_persona_rubric(base, persona, transcript, diff_txt, salience=salience)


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
        for p in (trial / "task" / "persona.json",
                  trial / "artifacts" / "persona.json"):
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


def parse_verdict(text: str, rubric: list[dict]) -> dict:
    """Parse the questionnaire JSON into per-dimension 1-5 ratings + an overall 0-1 reward.

    overall reward = weighted mean(dimension scores) normalized from 1-5 to 0-1.
    """
    ratings = {}
    self_evaluation = {}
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
            d = obj.get("ratings", {})
            for q in rubric:
                cell = d.get(q["key"], {})
                sc = cell.get("score") if isinstance(cell, dict) else cell
                if sc is not None:
                    ratings[q["key"]] = {"score": max(1, min(5, int(round(float(sc))))),
                                         "reason": str(cell.get("reason", ""))[:200] if isinstance(cell, dict) else "",
                                         "weight": float(q.get("weight", 1.0) or 1.0)}
            if ratings:
                break
        except Exception:
            pass
    if not ratings:
        return {"ratings": {}, "reward": 0.0, "overall_1to5": None,
                "self_evaluation": self_evaluation,
                "summary": "(unparsed) " + text[:160]}
    total_weight = sum(float(v.get("weight", 1.0) or 1.0) for v in ratings.values())
    avg5 = (
        sum(v["score"] * float(v.get("weight", 1.0) or 1.0) for v in ratings.values())
        / total_weight
        if total_weight
        else sum(v["score"] for v in ratings.values()) / len(ratings)
    )
    reward = round((avg5 - 1) / 4, 3)            # 1-5 -> 0-1
    summary = "; ".join(f"{k}={v['score']}" for k, v in ratings.items())
    return {
        "ratings": ratings,
        "reward": reward,
        "overall_1to5": round(avg5, 2),
        "self_evaluation": self_evaluation,
        "summary": summary,
    }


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
        vr["questionnaire"] = verdict.get("ratings", {})   # per-dimension 1-5 + reasons
        vr["self_evaluation"] = verdict.get("self_evaluation", {})
        if grading and grading.get("rubric"):
            vr["rubric"] = grading["rubric"]
            vr["rubric_mode"] = grading.get("rubric_mode")
        rj.write_text(json.dumps(res, indent=1))
    vdir = trial / "verifier"
    if vdir.exists():
        (vdir / "reward.txt").write_text(f"{verdict['reward']}\n")
        (vdir / "questionnaire.json").write_text(json.dumps(verdict.get("ratings", {}), indent=1))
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
    persona_salience = extract_persona_salience(persona_json, static_rubric_context, max_items=8)
    salience_txt = format_salience_for_prompt(persona_salience)
    if dynamic:
        rubric = load_rubric(
            trial,
            persona_json,
            interaction_signal,
            diff_txt,
            True,
            salience=persona_salience,
        )
        signals = evaluation_signals(persona_json, interaction_signal, diff_txt)
        rubric_mode = "persona_dynamic"
    else:
        rubric = base_rubric
        signals = []
        rubric_mode = "task_persona_static"
    if signals:
        signals_txt = "\n".join(
            f'  - {s["key"]}: {s["evidence"]} '
            f'(relevant: {", ".join(s.get("relevant_dimensions", []))})'
            for s in signals
        )
    else:
        signals_txt = "  - none; rubric dimensions were fixed before this interaction."
    questions = format_rubric_for_prompt(rubric)
    visible_evidence_rules = (
        "  - You are evaluating your own experience as the simulated user, not the hidden verifier result.\n"
        "  - Treat the transcript and diff below as the evidence you personally saw.\n"
        "  - Do not assume hidden tool output, hidden command stdout/stderr, hidden file contents, or hidden test results.\n"
        "  - If the assistant claims it showed evidence but the transcript only shows tool names or an empty diff, score that as an evidence/trust gap.\n"
        "  - Correctness may improve satisfaction only when the visible interaction gave you enough confidence as this persona."
    )
    user = (f"YOUR PERSONA & SITUATION:\n{persona}\n\n"
            f"TASK-SALIENT PERSONA TRAITS TO APPLY:\n{salience_txt}\n\n"
            f"WHAT YOU ASKED FOR (issue):\n{issue_txt}\n\n"
            f"WHAT YOU SAW THE ASSISTANT DO (transcript):\n{convo}\n\n"
            f"HUMAN-VISIBLE CODE CHANGE EVIDENCE (git diff captured for you):\n{diff_txt}\n\n"
            f"HARNESS-DETECTED EVALUATION SIGNALS TO CONSIDER:\n{signals_txt}\n\n"
            f"VISIBLE-EVIDENCE RULES FOR THIS SELF-EVALUATION:\n{visible_evidence_rules}\n\n"
            f"Fill out this persona-specific questionnaire as this user — rate each 1-5 "
            f"with a one-line reason. This questionnaire is a static persona evaluation "
            f"lens fixed before the interaction. It may use the task as context, but it "
            f"is not a hidden correctness rubric and it does not need a task-specific "
            f"dimension. Do not add, remove, merge, or reinterpret dimensions based on "
            f"the trajectory. The weights are for aggregation only; still rate every "
            f"question independently:\n"
            f"{questions}\n\n"
            "Also include a self_evaluation object that briefly explains your own "
            "experience as this persona. Reply with strict JSON:\n"
            '{"self_evaluation": {"persona_priorities": "...", '
            '"satisfied_by": "...", "friction_or_unmet_needs": "...", '
            '"correctness_vs_satisfaction": "..."}, '
            '"ratings": {"<key>": {"score": 1-5, "reason": "..."}}}.')
    if dry:
        return {"trial": trial.name, "reward": None, "summary": "(dry-run)",
                "rubric": [{"key": q["key"], "weight": q.get("weight", 1.0), "source": q.get("source")} for q in rubric],
                "persona_salience": persona_salience,
                "visible_evidence_rules": visible_evidence_rules,
                "rubric_mode": rubric_mode}
    out = call_capi(model, JUDGE_SYS, user)
    v = parse_verdict(out["text"], rubric)
    # persist the full grading process for the viewer: what the judge was asked + its raw reply
    grading = {"role": "same_simulated_user_satisfaction_feedback",
               "model": model, "system": JUDGE_SYS, "prompt": user,
               "raw_reply": out["text"], "rubric": rubric, "base_rubric": base_rubric,
               "rubric_mode": rubric_mode,
               "persona_salience": persona_salience,
               "visible_evidence_rules": visible_evidence_rules,
               "evaluation_signals": signals}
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
    ap.add_argument("--model", default="copilot:auto")
    ap.add_argument("--dry-run", action="store_true", help="don't call CAPI / don't write rewards")
    args = ap.parse_args()

    job = Path(args.job_dir) if args.job_dir else latest_job()
    trials = [d for d in job.iterdir() if d.is_dir() and (d / "result.json").exists()]
    if not trials:
        sys.exit(f"no trials with result.json under {job}")

    print(f"job: {job}")
    for t in sorted(trials):
        v = grade_trial(t, args.model, args.dry_run)
        if v.get("reward") is None:
            print(f"  {t.name:<42} DRY    rubric={v.get('rubric')}")
        else:
            print(f"  {t.name:<42} reward={v['reward']:<5} ({v.get('overall_1to5')}/5)  {v['summary']}")


if __name__ == "__main__":
    main()

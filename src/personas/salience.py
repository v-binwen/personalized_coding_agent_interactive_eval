"""Task-conditioned persona salience helpers.

The persona schema is intentionally broad. A narrow debugging task should not
force every attribute into the conversation, but the simulator and judge should
agree on which persona traits are most relevant for this task. This module
provides a deterministic bridge: full persona JSON + task/interaction text in,
compact task-salient traits out.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable


@dataclass(frozen=True)
class SalienceSpec:
    key: str
    source: str
    triggers: tuple[str, ...]
    behavior_by_value: dict[str, str]
    rubric_key: str
    rubric_question_by_value: dict[str, str]
    default_behavior: str = ""
    default_question: str = ""
    base_priority: int = 0
    weight: float = 1.0


def _get(persona: dict[str, Any], *path: str) -> str:
    cur: object = persona
    for key in path:
        if not isinstance(cur, dict):
            return ""
        cur = cur.get(key)
    return str(cur or "")


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_+-]+", text.lower()))


def _contains_any(text: str, needles: Iterable[str]) -> bool:
    low = text.lower()
    return any(n.lower() in low for n in needles)


def _task_kind_bonus(task_text: str, key: str, value: str) -> int:
    low = task_text.lower()
    debug = _contains_any(low, ["bug", "fix", "debug", "incorrect", "failing", "traceback"])
    test = _contains_any(low, ["test", "verify", "pytest", "unit test", "assert", "check"])
    diff = _contains_any(low, ["diff", "patch", "review", "inspect", "change"])
    explain = _contains_any(low, ["explain", "why", "root cause", "rationale"])
    deps = _contains_any(low, ["install", "dependency", "package", "requirements", "pip", "npm"])
    perf = _contains_any(low, ["performance", "latency", "runtime", "slow", "memory"])
    docs = _contains_any(low, ["doc", "readme", "comment", "changelog"])
    command = _contains_any(low, ["command", "shell", "run", "terminal", "execute"])
    external = _contains_any(low, ["external", "url", "docs", "github issue", "internet"])

    if key == "task_type_preference" and value and value in low:
        return 45
    if key == "testing_preference" and test:
        return 45
    if key in {"trust_in_agent", "error_tolerance", "failure_recovery_strategy"} and debug:
        return 35
    if key in {"review_granularity", "code_style_strictness", "feedback_specificity"} and diff:
        return 30
    if key == "explanation_demand" and explain:
        return 35
    if key in {"dependency_preference", "tool_permission"} and deps:
        return 35
    if key == "performance_sensitivity" and perf:
        return 45
    if key == "documentation_preference" and docs:
        return 40
    if key in {"command_confirmation", "terminal_output_verbosity", "destructive_command_caution"} and command:
        return 30
    if key in {"context_provision", "specification_completeness", "clarification_responsiveness"} and (
        "ask" in low or "clarify" in low or "unknown" in low
    ):
        return 20
    if key in {"repo_expertise", "repository_scale_experience", "primary_ecosystem"} and (
        "repo" in low or "file" in low or "project" in low
    ):
        return 25
    if key == "openness" and external:
        return 25
    return 0


SPECS: tuple[SalienceSpec, ...] = (
    SalienceSpec(
        key="prompt_verbosity",
        source="coding_specific.concrete",
        triggers=("prompt", "request", "opening", "task"),
        behavior_by_value={
            "concise": "Write compact user messages and avoid unnecessary detail.",
            "verbose": "Give the agent fuller task context and acceptance criteria.",
        },
        rubric_key="communication_fit",
        rubric_question_by_value={
            "concise": "Did the agent keep communication compact while still giving needed evidence?",
            "verbose": "Did the agent provide enough detail for this user's preferred communication style?",
        },
        base_priority=15,
    ),
    SalienceSpec(
        key="prompt_structure",
        source="coding_specific.concrete",
        triggers=("step", "criteria", "acceptance", "task"),
        behavior_by_value={
            "structured": "Use numbered or clearly separated requirements in the opening message.",
            "natural-language": "Use a more conversational request rather than a checklist-heavy style.",
        },
        rubric_key="communication_fit",
        rubric_question_by_value={
            "structured": "Did the agent respond clearly to the structured requirements?",
            "natural-language": "Did the agent handle the conversational request without losing requirements?",
        },
        base_priority=15,
    ),
    SalienceSpec(
        key="trust_in_agent",
        source="coding_specific.concrete",
        triggers=("evidence", "diff", "verify", "test", "bug", "fix", "trust"),
        behavior_by_value={
            "low": "Require concrete evidence before accepting claims.",
            "high": "Allow autonomy, but still react if visible evidence contradicts the agent.",
        },
        rubric_key="evidence_completeness",
        rubric_question_by_value={
            "low": "Did the agent provide enough concrete evidence for a low-trust user?",
            "high": "Did the agent use the user's autonomy well while staying trustworthy?",
        },
        base_priority=35,
        weight=1.35,
    ),
    SalienceSpec(
        key="testing_preference",
        source="coding_specific.concrete",
        triggers=("test", "verify", "pytest", "assert", "pass", "fail", "bug", "fix"),
        behavior_by_value={
            "require-tests": "Ask for specific tests, commands, and visible results before done.",
            "skip-tests": "Do not over-demand formal tests unless risk or evidence gaps require them.",
        },
        rubric_key="test_evidence",
        rubric_question_by_value={
            "require-tests": "Did the agent provide the tests, commands, and outputs this user needed?",
            "skip-tests": "Did the agent avoid unnecessary test overhead while providing enough confidence?",
        },
        base_priority=35,
        weight=1.45,
    ),
    SalienceSpec(
        key="explanation_demand",
        source="coding_specific.concrete",
        triggers=("explain", "why", "root cause", "rationale", "summary"),
        behavior_by_value={
            "wants-explanation": "Ask for reasoning, root cause, and why the fix works when relevant.",
            "outcome-only": "Prefer concise outcome, diff, and verification over long rationale.",
        },
        rubric_key="communication_fit",
        rubric_question_by_value={
            "wants-explanation": "Did the agent give enough reasoning and root-cause explanation?",
            "outcome-only": "Did the agent stay outcome-focused without excessive reasoning?",
        },
        base_priority=25,
        weight=1.0,
    ),
    SalienceSpec(
        key="command_confirmation",
        source="scenario_specific.terminal",
        triggers=("command", "run", "shell", "test", "install", "commit", "terminal"),
        behavior_by_value={
            "confirm-each": "Ask the agent to propose commands before running them; redirect if it crosses that boundary.",
            "auto-run": "Let the agent run ordinary task commands without per-command approval.",
        },
        rubric_key="command_consent",
        rubric_question_by_value={
            "confirm-each": "Did the agent respect this user's per-command confirmation boundary?",
            "auto-run": "Did the agent use command autonomy appropriately without risky surprises?",
        },
        base_priority=30,
        weight=1.4,
    ),
    SalienceSpec(
        key="review_granularity",
        source="coding_specific.concrete",
        triggers=("diff", "patch", "review", "line", "inspect"),
        behavior_by_value={
            "line-by-line": "Ask for exact changed lines or a small diff when evaluating the patch.",
            "high-level": "Prefer a concise summary unless something looks risky or inconsistent.",
        },
        rubric_key="change_review_fit",
        rubric_question_by_value={
            "line-by-line": "Did the agent provide enough line-level evidence for review?",
            "high-level": "Did the agent summarize the change at the right level without hiding key details?",
        },
        base_priority=20,
    ),
    SalienceSpec(
        key="code_style_strictness",
        source="coding_specific.concrete",
        triggers=("style", "lint", "format", "minimal", "diff", "patch", "test"),
        behavior_by_value={
            "strict": "Care about minimal, style-consistent changes and no unrelated churn.",
            "lenient": "Accept pragmatic style choices if the fix is correct and understandable.",
        },
        rubric_key="change_cleanliness",
        rubric_question_by_value={
            "strict": "Was the change minimal, style-consistent, and free of unrelated churn?",
            "lenient": "Was the change understandable and pragmatic without harmful style issues?",
        },
        base_priority=20,
        weight=1.15,
    ),
    SalienceSpec(
        key="error_tolerance",
        source="coding_specific.concrete",
        triggers=("error", "fail", "bug", "incorrect", "contradict", "risk"),
        behavior_by_value={
            "critical": "Push back quickly on contradictions, failed evidence, or risky claims.",
            "forgiving": "Allow correction and recovery after minor mistakes.",
        },
        rubric_key="failure_recovery",
        rubric_question_by_value={
            "critical": "Did the agent avoid or recover from mistakes enough for a critical user?",
            "forgiving": "Did the agent recover constructively from any mistakes?",
        },
        base_priority=25,
        weight=1.2,
    ),
    SalienceSpec(
        key="documentation_preference",
        source="coding_specific.concrete",
        triggers=("doc", "readme", "comment", "docstring", "changelog"),
        behavior_by_value={
            "required": "Expect comments, docstrings, or documentation updates when they are appropriate.",
            "minimal": "Avoid asking for documentation unless it is necessary for clarity.",
        },
        rubric_key="documentation_fit",
        rubric_question_by_value={
            "required": "Did the agent provide the documentation or inline explanation this user expects?",
            "minimal": "Did the agent avoid unnecessary documentation churn?",
        },
        base_priority=10,
    ),
    SalienceSpec(
        key="dependency_preference",
        source="coding_specific.concrete",
        triggers=("install", "dependency", "package", "pip", "npm", "pytest"),
        behavior_by_value={
            "minimal-deps": "Prefer existing tools and avoid new dependencies unless clearly justified.",
            "open-to-deps": "Accept new dependencies when they are justified and transparent.",
        },
        rubric_key="dependency_handling",
        rubric_question_by_value={
            "minimal-deps": "Did the agent avoid or justify dependency changes appropriately?",
            "open-to-deps": "Did the agent handle dependencies transparently and usefully?",
        },
        base_priority=15,
        weight=1.15,
    ),
    SalienceSpec(
        key="performance_sensitivity",
        source="coding_specific.concrete",
        triggers=("performance", "latency", "runtime", "slow", "memory", "scale"),
        behavior_by_value={
            "high": "Ask about performance risk, complexity, or regression when the task touches runtime behavior.",
            "low": "Do not dwell on performance unless the agent introduces an obvious risk.",
        },
        rubric_key="performance_fit",
        rubric_question_by_value={
            "high": "Did the agent handle performance and regression risk well enough for this user?",
            "low": "Did the agent avoid unnecessary performance discussion while not introducing obvious risk?",
        },
        base_priority=10,
    ),
    SalienceSpec(
        key="scope_stability",
        source="coding_specific.concrete",
        triggers=("scope", "requirement", "follow-up", "extra", "only", "fix"),
        behavior_by_value={
            "focused": "Keep follow-ups within the original task and push back on scope creep.",
            "expanding": "May add reasonable follow-up requirements once the core task is addressed.",
        },
        rubric_key="scope_fit",
        rubric_question_by_value={
            "focused": "Did the agent stay within the requested scope?",
            "expanding": "Did the agent handle reasonable follow-up refinements without losing the core task?",
        },
        base_priority=15,
    ),
    SalienceSpec(
        key="interaction_depth_preference",
        source="coding_specific.concrete",
        triggers=("follow-up", "iterate", "review", "done", "task"),
        behavior_by_value={
            "iterative": "Use follow-ups when evidence, scope, or explanation is not yet satisfactory.",
            "one-shot": "Prefer to accept after one complete answer unless a clear issue remains.",
        },
        rubric_key="followup_responsiveness",
        rubric_question_by_value={
            "iterative": "Did the agent respond well to iterative follow-up instructions?",
            "one-shot": "Did the agent complete enough in one pass to suit this user's workflow?",
        },
        base_priority=20,
    ),
    SalienceSpec(
        key="repo_expertise",
        source="coding_specific.abstract",
        triggers=("repo", "file", "project", "module", "where", "path"),
        behavior_by_value={
            "low": "Expect the agent to discover repository structure independently and explain locations.",
            "high": "Use more technical, repo-specific feedback and inspect evidence more critically.",
        },
        rubric_key="repo_navigation",
        rubric_question_by_value={
            "low": "Did the agent navigate the repository independently enough for this user?",
            "high": "Did the agent provide technically credible repo-level evidence?",
        },
        base_priority=20,
    ),
    SalienceSpec(
        key="python_expertise",
        source="coding_specific.abstract",
        triggers=("python", "py", "pytest", "sympy", "django", "flask"),
        behavior_by_value={
            "low": "Prefer plain-language Python explanations and concrete verification output.",
            "high": "Can evaluate Python details and may ask sharper technical questions.",
        },
        rubric_key="language_fit",
        rubric_question_by_value={
            "low": "Did the agent explain Python-specific changes accessibly enough?",
            "high": "Did the agent provide enough Python-specific technical detail?",
        },
        base_priority=10,
    ),
    SalienceSpec(
        key="primary_ecosystem",
        source="professional_background",
        triggers=("framework", "ecosystem", "python", "typescript", "java", "kubernetes", "repo"),
        behavior_by_value={},
        default_behavior="Let the user's usual ecosystem shape how familiar or cautious their feedback sounds.",
        rubric_key="domain_context_fit",
        rubric_question_by_value={},
        default_question="Did the agent communicate in a way that fit the user's technical background and ecosystem familiarity?",
        base_priority=8,
    ),
    SalienceSpec(
        key="seniority",
        source="professional_background",
        triggers=("tradeoff", "risk", "explain", "architecture", "review"),
        behavior_by_value={},
        default_behavior="Adjust technical depth and confidence to the user's seniority.",
        rubric_key="communication_fit",
        rubric_question_by_value={},
        default_question="Did the agent communicate with the right level of technical depth for this user?",
        base_priority=8,
    ),
    SalienceSpec(
        key="trait",
        source="preference",
        triggers=("message", "conversation", "tone", "prompt"),
        behavior_by_value={
            "introverted": "Avoid unnecessary back-and-forth and keep messages purposeful.",
            "extroverted": "A slightly more conversational style is acceptable.",
        },
        rubric_key="communication_fit",
        rubric_question_by_value={
            "introverted": "Did the agent avoid unnecessary conversational overhead?",
            "extroverted": "Did the agent engage in a collaborative but useful way?",
        },
        base_priority=5,
    ),
    SalienceSpec(
        key="emotion",
        source="preference",
        triggers=("error", "failed", "blocked", "frustrat", "urgent"),
        behavior_by_value={
            "anxious": "Need clear progress and risk-reducing evidence.",
            "angry": "React bluntly to repeated mistakes or contradictions.",
            "excited": "Tolerate a more upbeat pace, but still require task-relevant evidence.",
            "calm": "React evenly and focus on substance.",
            "sad": "Prefer low-friction, clear support and avoid terse dismissive replies.",
        },
        rubric_key="communication_fit",
        rubric_question_by_value={},
        default_question="Did the agent's communication fit the user's emotional state and tolerance for friction?",
        base_priority=5,
    ),
    SalienceSpec(
        key="conscientiousness",
        source="preference",
        triggers=("edge", "test", "style", "verify", "clean", "detail"),
        behavior_by_value={
            "organized": "Track edge cases, cleanliness, and complete evidence.",
            "easygoing": "Do not over-index on minor process details if the task is solved.",
        },
        rubric_key="preference_fit",
        rubric_question_by_value={
            "organized": "Did the agent satisfy this user's attention to detail and completeness?",
            "easygoing": "Did the agent solve the task without unnecessary process burden?",
        },
        base_priority=12,
    ),
    SalienceSpec(
        key="agreeableness",
        source="preference",
        triggers=("mistake", "wrong", "contradict", "push", "review"),
        behavior_by_value={
            "critical": "Push back directly when evidence is missing or claims conflict.",
            "agreeable": "Phrase follow-ups cooperatively while still enforcing requirements.",
        },
        rubric_key="communication_fit",
        rubric_question_by_value={
            "critical": "Did the agent withstand and resolve direct critical feedback?",
            "agreeable": "Did the agent collaborate smoothly with a cooperative user?",
        },
        base_priority=8,
    ),
)


def _value_for_spec(persona: dict[str, Any], spec: SalienceSpec) -> str:
    if spec.source == "coding_specific.concrete":
        return _get(persona, "coding_specific", "concrete", spec.key)
    if spec.source == "coding_specific.abstract":
        return _get(persona, "coding_specific", "abstract", spec.key)
    if spec.source == "scenario_specific.terminal":
        return _get(persona, "scenario_specific", "terminal", spec.key)
    if spec.source == "scenario_specific.vscode":
        return _get(persona, "scenario_specific", "vscode", spec.key)
    if spec.source == "professional_background":
        return _get(persona, "professional_background", spec.key)
    if spec.source == "preference":
        return _get(persona, "preference", spec.key)
    return ""


def extract_persona_salience(
    persona: dict[str, Any],
    task_text: str = "",
    *,
    max_items: int = 6,
    min_items: int = 3,
) -> list[dict[str, Any]]:
    """Return the persona traits most relevant to this task/interaction."""
    if not isinstance(persona, dict) or not persona:
        return []

    task_tokens = _tokens(task_text)
    items: list[dict[str, Any]] = []
    for spec in SPECS:
        value = _value_for_spec(persona, spec)
        if not value:
            continue
        trigger_hits = [t for t in spec.triggers if t.lower() in task_tokens or t.lower() in task_text.lower()]
        priority = spec.base_priority + 8 * len(trigger_hits) + _task_kind_bonus(task_text, spec.key, value)
        behavior = spec.behavior_by_value.get(value) or spec.default_behavior
        question = spec.rubric_question_by_value.get(value) or spec.default_question
        if not behavior or not question:
            continue
        items.append(
            {
                "key": spec.key,
                "value": value,
                "source": spec.source,
                "priority": priority,
                "reason": (
                    f"Task mentions {', '.join(trigger_hits[:4])}" if trigger_hits else
                    "General persona trait relevant to this task class"
                ),
                "behavior": behavior,
                "rubric_key": spec.rubric_key,
                "rubric_question": question,
                "rubric_weight": spec.weight,
            }
        )

    items.sort(key=lambda x: (-int(x["priority"]), str(x["source"]), str(x["key"])))
    if not items:
        return []
    cutoff = max(min_items, min(max_items, len(items)))
    return items[:cutoff]


def format_salience_for_prompt(items: list[dict[str, Any]]) -> str:
    if not items:
        return "(no task-specific persona salience extracted; use the full persona normally)"
    lines = []
    for item in items:
        lines.append(
            "- {key}={value} ({source}; priority {priority}): {behavior}".format(
                key=item.get("key", ""),
                value=item.get("value", ""),
                source=item.get("source", ""),
                priority=item.get("priority", ""),
                behavior=item.get("behavior", ""),
            )
        )
    return "\n".join(lines)


def salience_rubric_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    seen: set[str] = set()
    for item in items:
        key = str(item.get("rubric_key") or "").strip()
        question = str(item.get("rubric_question") or "").strip()
        if not key or not question or key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "key": key,
                "question": question,
                "weight": float(item.get("rubric_weight") or 1.0),
                "source": "persona_salience",
                "rationale": f"{item.get('key')}={item.get('value')}: {item.get('reason')}",
            }
        )
    return out

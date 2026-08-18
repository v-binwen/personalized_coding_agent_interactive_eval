"""SWE-Together-style Harbor agent with a Copilot code agent.

This wrapper makes the simulated user a controller around the real Copilot CLI
code agent, instead of making one outer coding agent shell out to another. The
loop is:

1. Ask a Copilot-backed user simulator for the opening user message.
2. Send that message to a persistent Copilot CLI code-agent session.
3. Show the user simulator only human-visible agent output, high-level agent
   activity, and git diff.
4. Let the user simulator decide to continue, send a follow-up, or finish.

Both the user simulator LLM call and the code agent use the GitHub Copilot CLI.
Simulator calls are prompt-only JSON decisions. Code-agent execution turns are
pre-authorized, while confirm-each personas first receive a shell/write-blocked
proposal turn so commands cannot run before the simulated user approves them.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from typing import override
except ImportError:  # pragma: no cover - Python < 3.12 compatibility for py_compile
    def override(func):  # type: ignore
        return func

from harbor.agents.installed.copilot_cli import CopilotCli
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext
from harbor.models.trajectories import (
    Agent,
    FinalMetrics,
    Observation,
    ObservationResult,
    Step,
    Trajectory,
)
from harbor.models.trial.paths import EnvironmentPaths
from src.personas.salience import (
    activate_persona_preferences,
    extract_interaction_policy,
    extract_persona_salience,
    format_active_preferences,
    format_opening_persona_guidance,
    format_salience_for_prompt,
    opening_persona_guidance,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _clip(text: object, limit: int) -> str:
    s = str(text or "").strip()
    return s if len(s) <= limit else s[:limit] + "... [harness truncated]"


AGENT_OUTPUT_OBSERVATION_LIMIT = 3000
AGENT_ACTIVITY_OBSERVATION_LIMIT = 6000
USER_OBSERVATION_PROTOCOL = "swe-together-style-v1"
PERSONA_ACTIVATION_PROTOCOL = "event-conditioned-v1"
COPILOT_CLI_VERSION = "1.0.80"
CLAUDE_CODE_VERSION = "2.1.232"
SIMULATOR_MESSAGE_TYPES = {
    "no-op",
    "question",
    "redirect",
    "new_requirement",
    "check_external",
}
CODE_AGENT_COMMIT_RULE = (
    "Do not run git commit or otherwise commit changes unless the simulated user "
    "explicitly asks you to commit. Leaving a visible working-tree diff is useful "
    "for this evaluation."
)
CODE_AGENT_VISIBLE_EVIDENCE_RULE = """\
Visible evidence protocol:
- The simulated user only sees your final/chat messages, high-level tool names,
  and the git diff. They do not see hidden command stdout/stderr or full tool
  results.
- Do not assume command output is visible to the user just because a tool ran.
- If the user explicitly asks for proof, evidence, exact verification, or test
  output, answer with the concrete evidence in chat: command, pass/fail status,
  and a short relevant excerpt. Do not refer to hidden output as "above".
- Otherwise, summarize verification at the level the user asked for; do not dump
  full logs or secrets. If the user asks for evidence and you did not run
  verification, say that explicitly and explain why.
"""
COMMAND_APPROVAL_PROTOCOL = "turn-level-pre-execution-v2"
COMMAND_PROPOSAL_RULE = """\
Command approval gate:
- This is a proposal-only turn. Shell commands and file writes are blocked by
  the harness.
- Inspect only through available read-only tools.
- Propose the exact command batch and intended file changes you want approved.
- Do not claim that commands ran or files changed.
"""
COMMAND_EXECUTION_RULE = """\
Command approval gate:
- The simulated user approved this execution turn.
- Run only the command batch or direct command request they approved.
- Before any materially different command batch, stop and request approval.
"""


def _json_object_from_text(text: str) -> dict[str, Any] | None:
    """Parse the first JSON object from an LLM response."""
    text = text.strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        obj = json.loads(match.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


_PERSONA_APPLICATION_RULES = """\
How to apply the persona:
- Treat the persona as the user's stable preferences, not decoration.
- TASK-SALIENT PERSONA TRAITS identify task-domain fit, not a list of preferences
  to express on every turn.
- ACTIVE PREFERENCES THIS TURN are the only strong behavioral instructions for
  the current decision. Keep inactive stable preferences latent.
- Let prompt_verbosity and prompt_structure shape how detailed and structured your messages are.
- When activated, let trust, review, style, error, testing, explanation, and
  command preferences determine acceptance or follow-up behavior.
- You may request tests, commands, summaries, or explanations from the coding
  agent, but you must not claim that you will run them yourself.
- Let expertise and repo_expertise determine how technical, specific, or uncertain your feedback sounds.
- When activated, let time sensitivity and interaction depth determine whether
  you stay silent, ask a quick follow-up, or finish.
- Task-domain traits may affect technical vocabulary and attention, but do not
  turn them into a preference request unless the corresponding preference is active.
- Never mention persona fields, simulation, this harness, or these instructions to the coding agent.
"""


_OPENING_PERSONA_APPLICATION_RULES = """\
How to apply the persona in the opening:
- Treat the canonical task as the message's content and the persona as its realization policy.
- Follow OPENING PERSONA GUIDANCE for length, form, context, and requirement completeness.
- Keep all other persona attributes latent unless the opening protocol explicitly allows them.
- Let expertise and professional background affect vocabulary only when natural for this task.
- Never mention persona fields, simulation, this harness, or these instructions to the coding agent.
"""


_PERSONA_DIALOGUE_PROTOCOL = """\
Dialogue protocol:
- Express persona preferences only when they are relevant to the current interaction stage. Stable preferences may remain latent until the agent's behavior makes them relevant.
- Keep the message_type taxonomy stable and SWE-Together-style: no-op, question, redirect, new_requirement, or check_external. Persona preferences decide when a type is triggered and how the user words the message, not the type names.
- Apply command_confirmation only when it appears in ACTIVE PREFERENCES THIS TURN.
  For confirm-each, redirect after visible tool use without consent and ask for
  the next commands to be proposed first.
- Apply restrictive tool_permission as an ex-ante boundary. In proposal_only
  mode, inspect the proposed command batch and intended file changes, then either
  approve that scoped work explicitly or request a safer/narrower proposal.
- Read-only inspection in proposal_only mode is allowed and is not itself a
  permission violation.
- Apply testing_preference only when activated by verification or a completion claim.
- Apply review, style, scope, dependency, documentation, and performance
  preferences only when their corresponding visible change event activated them.
- Apply error tolerance and failure recovery only after visible failure evidence.
- When deciding between message, continue, and done, use activated trust and
  interaction depth after observing both agent output and diff; do not surface
  inactive preferences merely because they exist in the full persona.
"""


_OPENING_DIALOGUE_PROTOCOL = """\
Opening-message protocol:
- Lead with the concrete repository problem or requested outcome. Preserve the canonical task's technical meaning and explicit constraints.
- Realize prompt verbosity, structure, context provision, and specification completeness through the message's form; never name those attributes.
- State at most the single process boundary supplied in OPENING PERSONA GUIDANCE. If none is supplied, do not add a generic process rule.
- Keep testing, diff review, explanation, documentation, style, performance, trust, and acceptance preferences latent until the corresponding interaction stage, unless the canonical task itself explicitly requires one.
- Do not add generic boilerplate about commits, branches, working-tree state, tests, diffs, scope, or documentation.
- Do not introduce the user's biography or professional profile unless it provides task-relevant context a real user would naturally mention.
- Use a natural task-appropriate framing such as a direct request, observed symptom, brief context, or focused question. Do not force every opening into the same frame.
- Do not turn the full persona or task-salience list into a checklist.
"""


def _preinstalled_copilot_install_command() -> str:
    expected = shlex.quote(COPILOT_CLI_VERSION)
    return (
        "set -euo pipefail; "
        'export PATH="$HOME/.local/bin:$PATH"; '
        'export COPILOT_AUTO_UPDATE="false"; '
        'current="$(copilot --version 2>/dev/null || true)"; '
        f'if [[ "$current" != *{expected}* ]]; then '
        "curl -fsSL https://gh.io/copilot-install "
        f"| VERSION={expected} bash; "
        "fi; "
        "copilot --version"
    )


class PreinstalledCopilot(CopilotCli):
    """Direct Copilot agent that reuses the CLI baked into the task image."""

    SUPPORTS_ATIF: bool = True

    @staticmethod
    @override
    def name() -> str:
        return "preinstalled-copilot"

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        command = f"bash -lc {shlex.quote(_preinstalled_copilot_install_command())}"
        await self.exec_as_agent(environment, command=command)


def _turn_budget_truncation(
    *,
    turn: int,
    hard_max_turns: int,
    action: str,
    message_type: str,
    message: str,
    reason: str,
) -> dict[str, Any] | None:
    if action == "done" or turn < hard_max_turns:
        return None
    return {
        "reason": "turn_budget_exhausted",
        "turn": turn,
        "pending_action": action,
        "pending_message_type": message_type,
        "pending_message": message,
        "pending_reason": reason,
    }


def _message_grants_command_approval(message: str) -> bool:
    text = str(message or "").strip()
    if not text:
        return False
    denied = (
        r"\b(?:do not|don't|dont|never)\s+(?:(?:\w+)\s+){0,3}"
        r"(?:proceed|go ahead|run|execute|apply|change|edit)\b",
        r"\b(?:not approved|approval (?:is )?not granted|hold off|wait before|"
        r"stop before)\b",
    )
    if any(re.search(pattern, text, flags=re.I) for pattern in denied):
        return False
    return bool(
        re.search(
            r"\b(?:approved?|go ahead|proceed|you may|please run|run (?:that|those|the)|"
            r"(?:run|execute|apply) (?:it|this|them)|"
            r"execute (?:that|those|the)|yes[, ]+(?:run|proceed|go ahead)|"
            r"(?:that|this|the) (?:batch|command|inspection|plan) "
            r"(?:is|looks) (?:fine|good|right)|"
            r"sounds good|that works|ok(?:ay)?(?:,|\.|$))\b",
            text,
            flags=re.I,
        )
    )


def _command_permission_flags(*, approval_required: bool, approved: bool) -> str:
    if approval_required and not approved:
        return "--allow-all-tools --deny-tool=shell --deny-tool=write"
    return "--yolo"


def _command_approval_reasons(
    interaction_policy: dict[str, dict[str, str]],
) -> tuple[str, ...]:
    reasons: list[str] = []
    if (
        (interaction_policy.get("command_confirmation") or {}).get("value")
        == "confirm-each"
    ):
        reasons.append("command_confirmation=confirm-each")
    if (
        (interaction_policy.get("tool_permission") or {}).get("value")
        == "restrictive"
    ):
        reasons.append("tool_permission=restrictive")
    return tuple(reasons)


def _classify_stop_outcome(
    stop_reason: str,
    *,
    truncation: dict[str, Any] | None = None,
    user_rejected: bool = False,
) -> str:
    reason = str(stop_reason or "").lower()
    if truncation is not None or reason.startswith("hard_max_turns_pending_"):
        return "hard_cap_pending_followup"
    if "timeout" in reason:
        return "timeout"
    if "infrastructure" in reason or "setup_failed" in reason:
        return "infrastructure_failure"
    if reason.startswith("simulated_user_done_"):
        return "user_rejected" if user_rejected else "user_accepted"
    return "normal_completion"


class UserEnabledCopilot(CopilotCli):
    """Copilot code agent with a Copilot-backed simulated user in the loop."""

    SUPPORTS_ATIF: bool = True

    def __init__(
        self,
        logs_dir: Path,
        *,
        user_simulator_backend: str | None = "copilot-cli",
        user_model: str | None = "auto",
        required_user_model: str | None = None,
        user_model_retries: int | str = 3,
        strict_user_model: bool | str = True,
        code_model: str | None = "auto",
        max_turns: int | str = 8,
        max_grace_turns: int | str = 2,
        max_consecutive_noops: int | str = 1,
        user_timeout_sec: int | str = 180,
        code_timeout_sec: int | str = 600,
        persona_json_path: str | None = None,
        repo_root: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(logs_dir=logs_dir, **kwargs)
        backend = (user_simulator_backend or "copilot-cli").strip().lower().replace("_", "-")
        if backend in {"copilot", "copilot-cli"}:
            backend = "copilot-cli"
        elif backend in {"claude", "claude-code"}:
            backend = "claude-code"
        else:
            raise ValueError(f"unknown user_simulator_backend: {user_simulator_backend}")
        self.user_simulator_backend = backend
        requested_user_model = user_model or "auto"
        required = (required_user_model or "").strip()
        if required and requested_user_model == required:
            # Some auto-routed Copilot models, including claude-haiku-4.5 in the
            # current CLI, are valid chosen models but invalid explicit --model
            # values. Route with auto, then verify the JSONL selected model.
            requested_user_model = "auto"
        self.user_model = requested_user_model
        self.required_user_model = required
        self.user_model_retries = max(1, int(user_model_retries))
        self.strict_user_model = str(strict_user_model).lower() not in {"0", "false", "no", "off"}
        self.code_model = code_model or self.model_name or "auto"
        self.max_turns = int(max_turns)
        self.max_grace_turns = int(max_grace_turns)
        if self.max_turns <= 0:
            raise ValueError("max_turns must be positive")
        if self.max_grace_turns < 0:
            raise ValueError("max_grace_turns must be non-negative")
        self.max_consecutive_noops = int(max_consecutive_noops)
        self.user_timeout_sec = int(user_timeout_sec)
        self.code_timeout_sec = int(code_timeout_sec)
        self.persona_json_path = str(persona_json_path or "").strip()
        self.repo_root = str(repo_root or "").strip() or "auto"
        self._resolved_repo_root = ""
        self._code_session_id = str(uuid.uuid4())
        self._host_events: list[dict[str, Any]] = []
        self._user_chosen_models: list[str] = []
        self._code_chosen_models: list[str] = []
        self._copilot_model_calls: list[dict[str, Any]] = []
        self._persona: dict[str, Any] = {}
        self._persona_salience: list[dict[str, Any]] = []
        self._interaction_policy: dict[str, dict[str, str]] = {}
        self._active_preference_history: list[dict[str, Any]] = []
        self._opening_persona_guidance: dict[str, Any] = {}
        self._command_approval_history: list[dict[str, Any]] = []
        self._simulator_message_type_counts: dict[str, int] = {
            message_type: 0 for message_type in sorted(SIMULATOR_MESSAGE_TYPES)
        }
        self._output_tokens = 0
        self._prompt_tokens = 0

    @staticmethod
    @override
    def name() -> str:
        return "user-enabled-copilot"

    def _model_flag(self, model: str | None) -> str:
        if not model:
            return ""
        return f"--model={shlex.quote(model.rsplit('/', 1)[-1])}"

    @staticmethod
    def _bash_command(inner: str) -> str:
        return f"bash -lc {shlex.quote(inner)}"

    def _copilot_env(self) -> dict[str, str]:
        token = (
            self._get_env("COPILOT_GITHUB_TOKEN")
            or self._get_env("GH_TOKEN")
            or self._get_env("GITHUB_TOKEN")
            or os.environ.get("COPILOT_GITHUB_TOKEN")
            or os.environ.get("GH_TOKEN")
            or os.environ.get("GITHUB_TOKEN")
        )
        env: dict[str, str] = {}
        if token:
            env.update(
                {
                    "COPILOT_GITHUB_TOKEN": token,
                    "GH_TOKEN": token,
                    "GITHUB_TOKEN": token,
                }
            )
        env.setdefault("COPILOT_AUTO_UPDATE", "false")
        return env

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        command = _preinstalled_copilot_install_command()
        await self.exec_as_agent(environment, command=self._bash_command(command))

    def _claude_code_env(self) -> dict[str, str]:
        token = (
            self._get_env("ANTHROPIC_AUTH_TOKEN")
            or self._get_env("COPILOT_GITHUB_TOKEN")
            or self._get_env("GH_TOKEN")
            or self._get_env("GITHUB_TOKEN")
            or os.environ.get("ANTHROPIC_AUTH_TOKEN")
            or os.environ.get("COPILOT_GITHUB_TOKEN")
            or os.environ.get("GH_TOKEN")
            or os.environ.get("GITHUB_TOKEN")
        )
        env: dict[str, str] = {}
        if token:
            env["ANTHROPIC_AUTH_TOKEN"] = token
        base_url = (
            self._get_env("ANTHROPIC_BASE_URL")
            or os.environ.get("ANTHROPIC_BASE_URL")
            or "https://api.githubcopilot.com"
        )
        env["ANTHROPIC_BASE_URL"] = base_url
        env["DISABLE_AUTOUPDATER"] = "1"
        return env

    def _host_write(self, name: str, text: str) -> None:
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / name).write_text(text, encoding="utf-8")

    def _append_event(self, kind: str, **data: Any) -> None:
        self._host_events.append(
            {"type": kind, "timestamp": _utc_now(), "data": data}
        )

    def _record_usage_from_jsonl(self, text: str) -> None:
        for raw in text.splitlines():
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except Exception:
                continue
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            if event.get("type") == "assistant.message":
                self._output_tokens += int(data.get("outputTokens") or 0)
            elif event.get("type") == "usage":
                self._prompt_tokens += int(event.get("input_tokens") or 0)
                self._output_tokens += int(event.get("output_tokens") or 0)

    def _record_claude_usage_from_jsonl(self, text: str) -> None:
        for raw in text.splitlines():
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except Exception:
                continue
            msg = event.get("message") if isinstance(event.get("message"), dict) else {}
            usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else {}
            if usage:
                self._prompt_tokens += int(usage.get("input_tokens") or 0)
                self._prompt_tokens += int(usage.get("cache_creation_input_tokens") or 0)
                self._prompt_tokens += int(usage.get("cache_read_input_tokens") or 0)
                self._output_tokens += int(usage.get("output_tokens") or 0)

    @staticmethod
    def _chosen_model_from_jsonl(text: str) -> str:
        chosen = ""
        observed = ""
        for raw in text.splitlines():
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except Exception:
                continue
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            if event.get("type") == "session.auto_mode_resolved":
                chosen = str(data.get("chosenModel") or chosen)
            elif event.get("type") in {"model.call_start", "assistant.message"}:
                observed = str(data.get("model") or observed)
        return chosen or observed

    def _record_copilot_model_call(
        self,
        *,
        role: str,
        turn: int,
        requested_model: str | None,
        chosen_model: str,
        label: str | None = None,
        attempt: int | None = None,
    ) -> None:
        call = {
            "role": role,
            "turn": turn,
            "requested_model": requested_model or None,
            "chosen_model": chosen_model or None,
        }
        if label is not None:
            call["label"] = label
        if attempt is not None:
            call["attempt"] = attempt
        self._copilot_model_calls.append(call)

    @staticmethod
    def _assistant_content(jsonl_text: str) -> str:
        content = ""
        for raw in jsonl_text.splitlines():
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except Exception:
                continue
            if event.get("type") == "assistant.message":
                data = event.get("data") or {}
                content = data.get("content") or content
            elif event.get("type") == "message" and event.get("role") == "assistant":
                content = CopilotCli._flatten_content(event.get("content")) or content
        return content.strip()

    @staticmethod
    def _claude_model_from_jsonl(jsonl_text: str) -> str:
        model = ""
        for raw in jsonl_text.splitlines():
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except Exception:
                continue
            if event.get("type") == "system":
                model = str(event.get("model") or model)
            msg = event.get("message") if isinstance(event.get("message"), dict) else {}
            model = str(msg.get("model") or model)
            usage_by_model = event.get("modelUsage") if isinstance(event.get("modelUsage"), dict) else {}
            if usage_by_model:
                model = next(iter(usage_by_model.keys()), model)
        return model

    @staticmethod
    def _claude_assistant_content(jsonl_text: str) -> str:
        contents: list[str] = []
        final_result = ""
        for raw in jsonl_text.splitlines():
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except Exception:
                continue
            if event.get("type") == "assistant":
                msg = event.get("message") if isinstance(event.get("message"), dict) else {}
                if msg.get("role") != "assistant":
                    continue
                for item in msg.get("content") or []:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text = str(item.get("text") or "").strip()
                        if text:
                            contents.append(text)
            elif event.get("type") == "result":
                final_result = str(event.get("result") or final_result).strip()
        return (final_result or "\n".join(contents)).strip()

    @staticmethod
    def _agent_activity(
        jsonl_text: str,
        limit: int = AGENT_ACTIVITY_OBSERVATION_LIMIT,
    ) -> str:
        """Return a SWE-Together-style user-visible activity trace.

        Keep raw tool arguments and results out of the simulator context. The
        simulator should see what a human user plausibly sees: the agent's
        visible narration and the fact that tools ran, not hidden tool payloads.
        """
        assistant_messages: list[str] = []
        activity: list[str] = []
        tool_names: dict[str, str] = {}
        lines: list[str] = []
        for raw in jsonl_text.splitlines():
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except Exception:
                continue
            typ = event.get("type")
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            if typ == "assistant.message":
                content = str(data.get("content") or "").strip()
                if content:
                    assistant_messages.append(content)
                    activity.append(f"assistant message: {_clip(content, 1200)}")
            elif typ == "message" and event.get("role") == "assistant":
                content = CopilotCli._flatten_content(event.get("content")).strip()
                if content:
                    assistant_messages.append(content)
                    activity.append(f"assistant message: {_clip(content, 1200)}")
            elif typ == "tool.execution_start":
                name = data.get("toolName") or "tool"
                call_id = str(data.get("toolCallId") or "")
                if call_id:
                    tool_names[call_id] = str(name)
                activity.append(f"tool start: {name}")
            elif typ == "tool.execution_complete":
                call_id = str(data.get("toolCallId") or "")
                name = tool_names.get(call_id, "tool")
                activity.append(f"tool complete: {name}")
            elif typ == "tool_use":
                name = str(event.get("name") or "tool")
                tool_id = str(event.get("id") or "")
                if tool_id:
                    tool_names[tool_id] = name
                activity.append(f"tool start: {name}")
            elif typ == "tool_result":
                tool_id = str(event.get("tool_use_id") or "")
                name = tool_names.get(tool_id, "tool")
                activity.append(f"tool complete: {name}")

        final_message = assistant_messages[-1] if assistant_messages else ""
        for item in activity:
            if final_message and item == f"assistant message: {_clip(final_message, 1200)}":
                continue
            lines.append(item)
        return _clip("\n".join(lines[-30:]), limit)

    async def _resolve_repo_root(self, environment: BaseEnvironment) -> str:
        """Find the repository directory inside the task container.

        Local toy tasks and DeepSWE use /app. Upstream SWE-bench eval images put
        the checkout in /testbed. Harbor's exec cwd must point at a directory
        that already exists, so resolve this once before starting the code agent.
        """
        configured = self.repo_root
        if not configured or configured.lower() == "auto":
            configured = (
                self._get_env("CODE_AGENT_REPO_ROOT")
                or os.environ.get("CODE_AGENT_REPO_ROOT")
                or configured
                or "auto"
            )
        candidates: list[str] = []
        if configured and configured.lower() != "auto":
            candidates.append(configured)
        candidates.extend(["/app", "/testbed", "/workspace"])

        seen: set[str] = set()
        unique_candidates = []
        for candidate in candidates:
            candidate = candidate.rstrip("/") or "/"
            if candidate not in seen:
                seen.add(candidate)
                unique_candidates.append(candidate)

        candidate_words = " ".join(shlex.quote(c) for c in unique_candidates)
        script = (
            f"for d in {candidate_words}; do "
            "[ -d \"$d\" ] || continue; "
            "if git -C \"$d\" rev-parse --show-toplevel >/dev/null 2>&1; then "
            "git -C \"$d\" rev-parse --show-toplevel; exit 0; "
            "fi; "
            "done; "
            f"for d in {candidate_words}; do "
            "[ -d \"$d\" ] || continue; "
            "printf '%s\\n' \"$d\"; exit 0; "
            "done; "
            "pwd"
        )
        result = await environment.exec(command=self._bash_command(script), cwd="/")
        repo_root = (result.stdout or "").strip().splitlines()[-1] if result.return_code == 0 else ""
        repo_root = repo_root.rstrip("/") or "/"
        if not repo_root.startswith("/"):
            repo_root = f"/{repo_root}"
        self._resolved_repo_root = repo_root
        self._append_event("repo_root_resolved", repo_root=repo_root, configured=configured)
        return repo_root

    async def _read_file_if_present(self, environment: BaseEnvironment, path: str) -> str:
        result = await environment.exec(
            command=f"test ! -f {shlex.quote(path)} || cat {shlex.quote(path)}",
            cwd="/",
        )
        if result.return_code != 0:
            return ""
        return result.stdout or ""

    async def _git_diff(self, environment: BaseEnvironment, repo_root: str) -> str:
        quoted_root = shlex.quote(repo_root)
        result = await environment.exec(
            command=self._bash_command(
                f"cd {quoted_root} || exit 0; "
                f"git config --global --add safe.directory {quoted_root} 2>/dev/null || true; "
                "git diff --no-color -- . 2>/dev/null || true; "
                "git ls-files --others --exclude-standard -z 2>/dev/null | "
                "while IFS= read -r -d \"\" f; do "
                "case \"$f\" in "
                "*__pycache__*|*.pyc|.pytest_cache/*|.venv/*|venv/*|node_modules/*) continue ;; "
                "esac; "
                "git diff --no-color --no-index /dev/null \"$f\" 2>/dev/null || true; "
                "done"
            ),
            cwd=repo_root,
        )
        return result.stdout or ""

    async def _git_snapshot(
        self,
        environment: BaseEnvironment,
        repo_root: str,
        label: str,
    ) -> str:
        """Capture working-tree state in an internal ref without changing HEAD."""
        quoted_root = shlex.quote(repo_root)
        safe_label = re.sub(r"[^a-zA-Z0-9._-]", "-", label)
        ref = f"refs/harbor-user-sim/{self._code_session_id}/{safe_label}"
        index_path = f"/tmp/harbor-user-sim-{self._code_session_id}-{safe_label}.index"
        result = await environment.exec(
            command=self._bash_command(
                "set -e; "
                f"cd {quoted_root}; "
                f"idx={shlex.quote(index_path)}; "
                'trap \'rm -f "$idx"\' EXIT; '
                'rm -f "$idx"; '
                f"git config --global --add safe.directory {quoted_root} 2>/dev/null || true; "
                'GIT_INDEX_FILE="$idx" git read-tree HEAD; '
                'GIT_INDEX_FILE="$idx" git add -u -- .; '
                "git ls-files --others --exclude-standard -z | "
                'while IFS= read -r -d "" f; do '
                'case "$f" in '
                '*__pycache__*|*.pyc|.pytest_cache/*|.venv/*|venv/*|node_modules/*) continue ;; '
                "esac; "
                'GIT_INDEX_FILE="$idx" git add -- "$f"; '
                "done; "
                'tree=$(GIT_INDEX_FILE="$idx" git write-tree); '
                'commit=$(printf "%s\\n" "harbor user-sim snapshot" | '
                "GIT_AUTHOR_NAME=harbor GIT_AUTHOR_EMAIL=harbor@local "
                "GIT_COMMITTER_NAME=harbor GIT_COMMITTER_EMAIL=harbor@local "
                'git commit-tree "$tree" -p HEAD); '
                f"git update-ref {shlex.quote(ref)} \"$commit\"; "
                f"printf '%s\\n' {shlex.quote(ref)}"
            ),
            cwd=repo_root,
        )
        snapshot = (result.stdout or "").strip().splitlines()
        if result.return_code != 0 or not snapshot:
            self._append_event(
                "git_snapshot_failed",
                label=label,
                return_code=result.return_code,
                stderr=_clip(result.stderr, 1000),
            )
            return ""
        self._append_event("git_snapshot", label=label, ref=snapshot[-1])
        return snapshot[-1]

    async def _incremental_git_diff(
        self,
        environment: BaseEnvironment,
        repo_root: str,
        previous_snapshot: str,
        current_snapshot: str,
    ) -> tuple[str, str]:
        """Return the current-turn diff and its evidence source."""
        if previous_snapshot and current_snapshot:
            quoted_root = shlex.quote(repo_root)
            result = await environment.exec(
                command=self._bash_command(
                    f"cd {quoted_root} || exit 1; "
                    f"git diff --no-color {shlex.quote(previous_snapshot)} "
                    f"{shlex.quote(current_snapshot)} -- ."
                ),
                cwd=repo_root,
            )
            if result.return_code == 0:
                return result.stdout or "", "incremental_snapshot"
            self._append_event(
                "incremental_git_diff_failed",
                return_code=result.return_code,
                stderr=_clip(result.stderr, 1000),
            )

        diff = await self._git_diff(environment, repo_root)
        self._append_event(
            "git_diff_fallback",
            reason="missing or invalid git snapshot",
        )
        return diff, "cumulative_fallback"

    async def _task_context_for_code_agent(
        self,
        environment: BaseEnvironment,
        instruction: str,
        repo_root: str,
    ) -> str:
        issue_raw = await self._read_file_if_present(environment, f"{repo_root}/issue.json")
        if not issue_raw.strip() and repo_root != "/app":
            issue_raw = await self._read_file_if_present(environment, "/app/issue.json")
        if issue_raw.strip():
            try:
                issue = json.loads(issue_raw)
                pieces = [
                    f"Source: {issue.get('source', 'local task')}",
                    f"Instance: {issue.get('instance_id', '')}",
                    f"Title: {issue.get('title', '')}",
                    f"Problem statement: {issue.get('problem_statement', '')}",
                ]
                goal = issue.get("persona_goal")
                if goal:
                    pieces.append(f"User goal: {goal}")
                return "\n".join(p for p in pieces if p and not p.endswith(": "))
            except Exception:
                return issue_raw

        # Fallback for older persona-driving tasks: keep the user-visible task
        # content but remove the harness instructions that told a previous outer
        # agent to invoke Copilot as a subprocess.
        text = re.split(r"\n#?\s*How to use .*", instruction, maxsplit=1, flags=re.I)[0]
        text = re.sub(r"You (will|should).*?yourself.*?\n", "", text, flags=re.I | re.S)
        return text.strip() or instruction

    async def _task_context_for_salience(
        self,
        environment: BaseEnvironment,
        task_context: str,
        repo_root: str,
    ) -> str:
        """Augment canonical task text with persona-independent repository signals."""
        result = await environment.exec(
            command=self._bash_command("git ls-files"),
            cwd=repo_root,
        )
        language_by_suffix = {
            ".py": "python",
            ".pyi": "python",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".js": "javascript",
            ".jsx": "javascript",
            ".java": "java",
            ".cpp": "cpp",
            ".cc": "cpp",
            ".cxx": "cpp",
            ".hpp": "cpp",
            ".go": "go",
            ".rs": "rust",
        }
        counts: dict[str, int] = {}
        if result.return_code == 0:
            for raw_path in (result.stdout or "").splitlines():
                language = language_by_suffix.get(Path(raw_path.strip()).suffix.lower())
                if language:
                    counts[language] = counts.get(language, 0) + 1
        languages = [
            language
            for language, _count in sorted(
                counts.items(),
                key=lambda item: (-item[1], item[0]),
            )[:2]
        ]
        if not languages:
            return task_context
        return f"{task_context}\nRepository language signals: {', '.join(languages)}"

    async def _simulator_context_with_salience(
        self,
        environment: BaseEnvironment,
        simulator_context: str,
        task_context: str,
        repo_root: str,
    ) -> str:
        persona_raw = ""
        if self.persona_json_path:
            try:
                p = Path(self.persona_json_path)
                if p.exists():
                    persona_raw = p.read_text(encoding="utf-8")
            except Exception:
                persona_raw = ""
        if not persona_raw.strip():
            persona_raw = await self._read_file_if_present(environment, f"{repo_root}/persona.json")
        if not persona_raw.strip() and repo_root != "/app":
            persona_raw = await self._read_file_if_present(environment, "/app/persona.json")
        if not persona_raw.strip():
            return simulator_context
        try:
            persona = json.loads(persona_raw)
        except Exception:
            return simulator_context
        if not isinstance(persona, dict):
            return simulator_context

        salience = extract_persona_salience(persona, task_context, max_items=3)
        self._persona = persona
        self._persona_salience = salience
        self._interaction_policy = extract_interaction_policy(persona)
        self._opening_persona_guidance = opening_persona_guidance(persona, task_context)
        self._host_write("persona-full.json", json.dumps(persona, indent=2, ensure_ascii=False))
        self._host_write(
            "persona-interaction-policy.json",
            json.dumps(self._interaction_policy, indent=2, ensure_ascii=False),
        )
        self._host_write(
            "persona-salience.json",
            json.dumps(salience, indent=2, ensure_ascii=False),
        )
        self._host_write("persona-salience.txt", format_salience_for_prompt(salience))
        self._append_event("persona_salience", items=salience)
        self._host_write(
            "opening-persona-guidance.json",
            json.dumps(self._opening_persona_guidance, indent=2, ensure_ascii=False),
        )
        self._append_event(
            "opening_persona_guidance",
            guidance=self._opening_persona_guidance,
        )
        return (
            f"{simulator_context}\n\n"
            "TASK-SALIENT PERSONA TRAITS FOR THIS CASE:\n"
            f"{format_salience_for_prompt(salience)}\n\n"
            "Use these as task/domain context. They do not imply that every listed "
            "trait should be expressed in every message; turn-level interaction "
            "preferences are activated separately."
        )

    def _sim_opening_prompt(self, simulator_context: str) -> str:
        return (
            "You are the simulated software user described below. You are about to "
            "send the first message to a coding agent under evaluation.\n\n"
            f"{_OPENING_PERSONA_APPLICATION_RULES}\n"
            f"{_OPENING_DIALOGUE_PROTOCOL}\n"
            "Important harness rule: the coding agent under test is already GitHub "
            "Copilot CLI. Do not ask it to invoke Copilot CLI, install Copilot, or run "
            "another AI agent. Send a normal user request in your persona's style.\n"
            "You cannot run tests or shell commands yourself in this evaluation. "
            "Do not claim that you will run them locally.\n\n"
            "OPENING PERSONA GUIDANCE:\n"
            f"{format_opening_persona_guidance(self._opening_persona_guidance)}\n\n"
            f"PERSONA AND TASK CONTEXT:\n{simulator_context}\n\n"
            "Return STRICT JSON only:\n"
            "{\"message\": \"the exact first user message to send\"}"
        )

    def _sim_decision_prompt(
        self,
        simulator_context: str,
        transcript: list[dict[str, str]],
        *,
        agent_output: str,
        agent_activity: str,
        code_changes_diff: str,
        elapsed_sec: float,
        turn_duration_sec: float,
        is_completion_attempt: bool,
        active_preferences: list[dict[str, Any]],
        command_gate_mode: str,
    ) -> str:
        compact_transcript = "\n".join(
            f"{m['role'].upper()}: {_clip(m['content'], 1200)}" for m in transcript[-12:]
        )
        return (
            "You are the same simulated software user. Decide what you would do next "
            "after seeing the coding agent's latest work.\n\n"
            f"{_PERSONA_APPLICATION_RULES}\n"
            f"{_PERSONA_DIALOGUE_PROTOCOL}\n"
            "You cannot edit files or run shell commands in this simulator call. You "
            "can only decide whether to say something to the coding agent, silently let "
            "it continue, or finish because you are satisfied. Do not claim that you "
            "will personally run tests, inspect files, or apply code changes. If you "
            "need more evidence, ask the coding agent for it.\n\n"
            "The latest observation is intentionally limited to human-visible "
            "information: agent-facing messages, high-level tool names, and the "
            "current turn's incremental git diff. It excludes raw tool arguments, "
            "command output, and hidden "
            "tool results; do not act as if you saw those hidden details.\n\n"
            "Available actions:\n"
            "- message: send a user follow-up, question, correction, verification request, or approval note.\n"
            "- continue: say nothing and let the coding agent continue.\n"
            "- done: finish because the experience is satisfactory enough.\n\n"
            "SWE-Together-style message_type values:\n"
            "- no-op: no user-visible intervention is needed right now.\n"
            "- question: ask for status, clarification, evidence, test results, or explanation.\n"
            "- redirect: steer the agent back to the task, correct an error, or enforce an existing boundary.\n"
            "- new_requirement: add a follow-up requirement or refinement beyond the immediately completed work.\n"
            "- check_external: ask the agent to check an external artifact or system that is part of the task context.\n\n"
            "Use message_type=no-op for action=continue. For action=message, choose "
            "one of question, redirect, new_requirement, or check_external. Persona "
            "preferences should influence the trigger and wording, not invent new "
            "message_type labels. An approval that tells the agent to proceed is "
            "action=message with message_type=redirect, never no-op.\n\n"
            "ACTIVE PREFERENCES THIS TURN:\n"
            f"{format_active_preferences(active_preferences)}\n\n"
            f"PERSONA AND TASK CONTEXT:\n{simulator_context}\n\n"
            f"CONVERSATION SO FAR:\n{compact_transcript}\n\n"
            "TURN STATUS:\n"
            f"- Elapsed: {elapsed_sec:.1f} seconds\n"
            f"- This coding-agent turn: {turn_duration_sec:.1f} seconds\n"
            f"- Agent is signaling completion: {'yes' if is_completion_attempt else 'no'}\n"
            f"- Command gate: {command_gate_mode}\n"
            "- In proposal_only mode, read-only inspection may be visible, but shell "
            "commands and file writes were blocked by the harness. Do not count that "
            "read-only activity as a command-consent violation.\n\n"
            "AGENT ACTIVITY THIS TURN "
            "(tool names only; arguments and results are hidden):\n"
            f"{_clip(agent_activity or '(none)', AGENT_ACTIVITY_OBSERVATION_LIMIT)}\n\n"
            "AGENT OUTPUT:\n"
            f"{_clip(agent_output or '(no final agent message)', AGENT_OUTPUT_OBSERVATION_LIMIT)}\n\n"
            "CODE CHANGES THIS TURN:\n"
            f"```diff\n{code_changes_diff or '(no code changes this turn)'}\n```\n\n"
            "Return STRICT JSON only:\n"
            "{\"action\": \"message|continue|done\", "
            "\"message_type\": \"no-op|question|redirect|new_requirement|check_external\", "
            "\"message\": \"\", "
            "\"reason\": \"one short reason\", \"satisfaction\": 1}"
        )

    async def _run_simulator_json(
        self,
        environment: BaseEnvironment,
        prompt: str,
        turn: int,
        label: str,
    ) -> tuple[str, dict[str, Any] | None, str]:
        self._host_write(f"user-simulator-{label}-{turn:02d}-prompt.txt", prompt)
        if self.user_simulator_backend == "claude-code":
            return await self._run_claude_code_simulator_json(environment, prompt, turn, label)
        return await self._run_copilot_simulator_json(environment, prompt, turn, label)

    async def _run_copilot_simulator_json(
        self,
        environment: BaseEnvironment,
        prompt: str,
        turn: int,
        label: str,
    ) -> tuple[str, dict[str, Any] | None, str]:
        base_name = f"user-simulator-{label}-{turn:02d}.jsonl"
        attempts = self.user_model_retries if self.required_user_model else 1
        last_content = ""
        last_parsed: dict[str, Any] | None = None
        last_chosen_model = ""

        for attempt in range(1, attempts + 1):
            name = base_name if attempt == 1 else f"user-simulator-{label}-{turn:02d}-attempt-{attempt:02d}.jsonl"
            path = EnvironmentPaths.agent_dir / name
            inner = (
                'export PATH="$HOME/.local/bin:$PATH"; '
                f"timeout --kill-after=10s {self.user_timeout_sec}s copilot "
                f"--prompt={shlex.quote(prompt)} "
                f"{self._model_flag(self.user_model)} "
                "--output-format=json "
                "--silent "
                "--no-custom-instructions "
                "--no-ask-user "
                "--disable-builtin-mcps "
                f"2>&1 </dev/null | stdbuf -oL tee {path}"
            )
            command = self._bash_command(inner)
            result = await self.exec_as_agent(
                environment,
                command=command,
                env=self._copilot_env(),
                cwd="/tmp",
                timeout_sec=self.user_timeout_sec,
            )
            stdout = result.stdout or ""
            self._host_write(name, stdout)
            if name != base_name:
                self._host_write(base_name, stdout)
            self._record_usage_from_jsonl(stdout)
            content = self._assistant_content(stdout)
            parsed = _json_object_from_text(content)
            chosen_model = self._chosen_model_from_jsonl(stdout)
            if chosen_model:
                self._user_chosen_models.append(chosen_model)
            self._record_copilot_model_call(
                role="user_simulator",
                label=label,
                turn=turn,
                requested_model=self.user_model,
                chosen_model=chosen_model,
                attempt=attempt,
            )
            self._append_event(
                "user_simulator_call",
                label=label,
                turn=turn,
                backend=self.user_simulator_backend,
                model=self.user_model,
                chosen_model=chosen_model or None,
                required_model=self.required_user_model or None,
                attempt=attempt,
                raw_content=content,
                parsed=parsed,
            )

            last_content = content
            last_parsed = parsed
            last_chosen_model = chosen_model
            if not self.required_user_model or chosen_model == self.required_user_model:
                return content, parsed, chosen_model

        mismatch = {
            "label": label,
            "turn": turn,
            "requested_model": self.user_model,
            "required_model": self.required_user_model,
            "last_chosen_model": last_chosen_model or None,
            "attempts": attempts,
        }
        self._append_event("user_simulator_model_mismatch", **mismatch)
        if self.strict_user_model:
            raise RuntimeError(
                "User simulator model requirement was not met: "
                f"required {self.required_user_model}, got {last_chosen_model or 'unknown'}"
            )
        return last_content, last_parsed, last_chosen_model

    async def _run_claude_code_simulator_json(
        self,
        environment: BaseEnvironment,
        prompt: str,
        turn: int,
        label: str,
    ) -> tuple[str, dict[str, Any] | None, str]:
        name = f"user-simulator-{label}-{turn:02d}.jsonl"
        path = EnvironmentPaths.agent_dir / name
        model = self.user_model or "claude-opus-4-8"
        inner = (
            'export PATH="$HOME/.local/bin:$PATH"; '
            "if ! command -v claude >/dev/null 2>&1; then "
            f"curl -fsSL https://claude.ai/install.sh | bash -s {CLAUDE_CODE_VERSION} >/dev/null; "
            "fi; "
            'export PATH="$HOME/.local/bin:$PATH"; '
            f"timeout --kill-after=10s {self.user_timeout_sec}s claude "
            "--print "
            "--verbose "
            "--output-format=stream-json "
            "--no-session-persistence "
            "--tools '' "
            f"--model {shlex.quote(model)} "
            f"-- {shlex.quote(prompt)} "
            f"2>&1 </dev/null | stdbuf -oL tee {path}"
        )
        command = self._bash_command(inner)
        result = await self.exec_as_agent(
            environment,
            command=command,
            env=self._claude_code_env(),
            cwd="/tmp",
            timeout_sec=self.user_timeout_sec,
        )
        stdout = result.stdout or ""
        self._host_write(name, stdout)
        self._record_claude_usage_from_jsonl(stdout)
        content = self._claude_assistant_content(stdout)
        parsed = _json_object_from_text(content)
        chosen_model = self._claude_model_from_jsonl(stdout) or model
        if chosen_model:
            self._user_chosen_models.append(chosen_model)
        self._append_event(
            "user_simulator_call",
            label=label,
            turn=turn,
            backend=self.user_simulator_backend,
            model=model,
            chosen_model=chosen_model or None,
            required_model=None,
            attempt=1,
            raw_content=content,
            parsed=parsed,
        )
        return content, parsed, chosen_model

    async def _run_code_agent_turn(
        self,
        environment: BaseEnvironment,
        prompt: str,
        turn: int,
        repo_root: str,
        *,
        approval_required: bool = False,
        approved: bool = True,
    ) -> tuple[str, str, str, str]:
        path = EnvironmentPaths.agent_dir / f"code-agent-turn-{turn:02d}.jsonl"
        session_flag = (
            f"--session-id={shlex.quote(self._code_session_id)}"
            if turn == 1
            else f"--resume={shlex.quote(self._code_session_id)}"
        )
        permission_flags = _command_permission_flags(
            approval_required=approval_required,
            approved=approved,
        )
        gate_mode = (
            "proposal_only"
            if approval_required and not approved
            else ("approved_execution" if approval_required else "autonomous_execution")
        )
        self._command_approval_history.append(
            {
                "turn": turn,
                "required": approval_required,
                "approved": approved if approval_required else None,
                "mode": gate_mode,
                "enforcement_scope": (
                    "shell_and_write_blocked_before_turn_approval"
                    if approval_required
                    else "not_applicable"
                ),
            }
        )
        inner = (
            'export PATH="$HOME/.local/bin:$PATH"; '
            f"timeout --kill-after=10s {self.code_timeout_sec}s copilot "
            f"{session_flag} "
            f"--prompt={shlex.quote(prompt)} "
            f"{self._model_flag(self.code_model)} "
            f"{permission_flags} "
            "--output-format=json "
            "--no-custom-instructions "
            "--no-ask-user "
            f"2>&1 </dev/null | stdbuf -oL tee {path}"
        )
        command = self._bash_command(inner)
        result = await self.exec_as_agent(
            environment,
            command=command,
            env=self._copilot_env(),
            cwd=repo_root,
            timeout_sec=self.code_timeout_sec,
        )
        stdout = result.stdout or ""
        self._host_write(path.name, stdout)
        self._record_usage_from_jsonl(stdout)
        content = self._assistant_content(stdout)
        activity = self._agent_activity(stdout)
        chosen_model = self._chosen_model_from_jsonl(stdout)
        if chosen_model:
            self._code_chosen_models.append(chosen_model)
        self._record_copilot_model_call(
            role="code_agent",
            turn=turn,
            requested_model=self.code_model,
            chosen_model=chosen_model,
        )
        self._append_event(
            "code_agent_turn",
            turn=turn,
            model=self.code_model,
            chosen_model=chosen_model or None,
            session_id=self._code_session_id,
            output=content,
            agent_activity=activity,
            command_gate_mode=gate_mode,
        )
        return content, activity, stdout, chosen_model

    @staticmethod
    def _opening_from_parsed(content: str, parsed: dict[str, Any] | None) -> str:
        if parsed:
            msg = parsed.get("message")
            if isinstance(msg, str) and msg.strip():
                return msg.strip()
        return content.strip() or "Please work on the task and report what you changed and verified."

    @staticmethod
    def _normalize_message_type(raw: object, *, action: str, has_message: bool) -> str:
        value = str(raw or "").lower().strip().replace("-", "_")
        aliases = {
            "noop": "no-op",
            "no_op": "no-op",
            "wait": "no-op",
            "continue": "no-op",
            "clarification": "question",
            "verification_request": "question",
            "boundary_reminder": "redirect",
            "correction": "redirect",
            "scope_control": "redirect",
            "requirement": "new_requirement",
            "new-requirement": "new_requirement",
            "external_check": "check_external",
            "check-external": "check_external",
        }
        value = aliases.get(value, value)
        if value == "no-op" and action == "message" and has_message:
            return "redirect"
        if value in SIMULATOR_MESSAGE_TYPES:
            return value
        if action == "continue" or not has_message:
            return "no-op"
        return "question"

    @staticmethod
    def _action_from_parsed(content: str, parsed: dict[str, Any] | None) -> tuple[str, str, str, str]:
        if parsed:
            raw_action = str(parsed.get("action") or "").lower().strip().replace("-", "_")
            message = str(parsed.get("message") or "").strip()
            reason = str(parsed.get("reason") or "").strip()
            if raw_action in SIMULATOR_MESSAGE_TYPES and raw_action != "no-op":
                action = "message"
                message_type = raw_action
            else:
                action = raw_action
                message_type = str(parsed.get("message_type") or "").strip()
            if action in {"done", "finish", "approve", "accept"}:
                return (
                    "done",
                    message,
                    reason,
                    UserEnabledCopilot._normalize_message_type(
                        message_type, action="done", has_message=bool(message)
                    ),
                )
            if action in {"continue", "no-op", "no_op", "noop", "wait"}:
                return "continue", "", reason, "no-op"
            if message:
                return (
                    "message",
                    message,
                    reason,
                    UserEnabledCopilot._normalize_message_type(
                        message_type, action="message", has_message=True
                    ),
                )
        # If the model did not follow JSON but produced text, treat it as a user
        # follow-up so the interaction can continue instead of failing the trial.
        text = content.strip()
        return (
            ("message", text, "unparsed simulator response", "redirect")
            if text
            else ("continue", "", "empty simulator response", "no-op")
        )

    def _write_trajectory(
        self,
        steps: list[Step],
        context: AgentContext,
        stop_reason: str,
        *,
        agent_turns_completed: int,
        truncation: dict[str, Any] | None,
        user_rejected: bool = False,
    ) -> None:
        if not steps:
            steps = [
                Step(
                    step_id=1,
                    timestamp=_utc_now(),
                    source="system",
                    message="No user/code-agent turns were recorded.",
                    extra={"stop_reason": stop_reason},
                )
            ]
        stop_outcome = _classify_stop_outcome(
            stop_reason,
            truncation=truncation,
            user_rejected=user_rejected,
        )
        command_approval_reasons = _command_approval_reasons(
            self._interaction_policy
        )
        command_approval_required = bool(command_approval_reasons)
        protocol_extra = {
            "command_approval_protocol": COMMAND_APPROVAL_PROTOCOL,
            "command_approval_required": command_approval_required,
            "command_approval_reasons": list(command_approval_reasons),
            "command_approval_scope": (
                "turn-level pre-execution shell/write gate; not per-tool mediation"
                if command_approval_required
                else "not applicable"
            ),
            "command_approval_history": self._command_approval_history,
            "stop_reason": stop_reason,
            "stop_outcome": stop_outcome,
            "max_turns": self.max_turns,
            "max_grace_turns": self.max_grace_turns,
            "hard_max_turns": self.max_turns + self.max_grace_turns,
            "agent_turns_completed": agent_turns_completed,
            "grace_turns_used": max(0, agent_turns_completed - self.max_turns),
            "truncated": truncation is not None,
            "truncation": truncation,
        }
        trajectory = Trajectory(
            schema_version="ATIF-v1.7",
            session_id="user-enabled-copilot",
            agent=Agent(
                name=self.name(),
                version=self.version() or "unknown",
                model_name=(
                    f"user={self.user_model}"
                    + (f" required={self.required_user_model}" if self.required_user_model else "")
                    + f"; code={self.code_model}"
                ),
            ),
            steps=steps,
            final_metrics=FinalMetrics(
                total_prompt_tokens=self._prompt_tokens or None,
                total_completion_tokens=self._output_tokens or None,
                total_steps=len(steps),
                extra={
                    "code_agent": "copilot-cli",
                    "user_simulator": self.user_simulator_backend,
                    "user_model": self.user_model,
                    "required_user_model": self.required_user_model or None,
                    "user_chosen_models": self._user_chosen_models,
                    "code_model": self.code_model,
                    "code_chosen_models": self._code_chosen_models,
                    "copilot_model_calls": self._copilot_model_calls,
                    "code_session_id": self._code_session_id,
                    "repo_root": self._resolved_repo_root or None,
                    "persona_salience": self._persona_salience,
                    "persona_interaction_policy": self._interaction_policy,
                    "persona_activation_protocol": PERSONA_ACTIVATION_PROTOCOL,
                    "active_preference_history": self._active_preference_history,
                    "opening_persona_guidance": self._opening_persona_guidance,
                    "user_observation_protocol": USER_OBSERVATION_PROTOCOL,
                    "simulator_message_type_counts": self._simulator_message_type_counts,
                    **protocol_extra,
                },
            ),
        )
        self._host_write(
            "trajectory.json",
            json.dumps(trajectory.to_json_dict(), indent=2, ensure_ascii=False),
        )
        self._host_write(
            "user-enabled-copilot.jsonl",
            "\n".join(json.dumps(e, ensure_ascii=False) for e in self._host_events) + "\n",
        )
        readable = []
        for step in steps:
            role = "USER" if step.source == "user" else "CODE_AGENT"
            extra = step.extra or {}
            kind = extra.get("role")
            chosen_model = extra.get("chosen_model")
            model_note = f" [model: {chosen_model}]" if chosen_model else ""
            readable.append(f"## {role}{f' ({kind})' if kind else ''}{model_note}\n{step.message}\n")
            if step.observation:
                for result in step.observation.results:
                    readable.append(f"### observation\n{result.content}\n")
        self._host_write("user-enabled-copilot.txt", "\n".join(readable))
        context.n_input_tokens = self._prompt_tokens or None
        context.n_output_tokens = self._output_tokens or 0
        context.metadata = {
            "agent": self.name(),
            "code_agent": "copilot-cli",
            "user_simulator": self.user_simulator_backend,
            "user_model": self.user_model,
            "required_user_model": self.required_user_model or None,
            "user_chosen_models": self._user_chosen_models,
            "code_model": self.code_model,
            "code_chosen_models": self._code_chosen_models,
            "copilot_model_calls": self._copilot_model_calls,
            "code_session_id": self._code_session_id,
            "repo_root": self._resolved_repo_root or None,
            "persona_salience": self._persona_salience,
            "persona_interaction_policy": self._interaction_policy,
            "persona_activation_protocol": PERSONA_ACTIVATION_PROTOCOL,
            "active_preference_history": self._active_preference_history,
            "opening_persona_guidance": self._opening_persona_guidance,
            "user_observation_protocol": USER_OBSERVATION_PROTOCOL,
            "simulator_message_type_counts": self._simulator_message_type_counts,
            **protocol_extra,
        }

    @override
    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        repo_root = await self._resolve_repo_root(environment)
        previous_snapshot = await self._git_snapshot(environment, repo_root, "baseline")
        code_task_context = await self._task_context_for_code_agent(environment, instruction, repo_root)
        task_salience_context = await self._task_context_for_salience(
            environment,
            code_task_context,
            repo_root,
        )
        self._host_write("task-salience-context.txt", task_salience_context)
        simulator_context = await self._simulator_context_with_salience(
            environment,
            self.render_instruction(instruction),
            task_salience_context,
            repo_root,
        )

        steps: list[Step] = []
        transcript: list[dict[str, str]] = []
        step_id = 1
        stop_reason = "hard_max_turns"
        truncation: dict[str, Any] | None = None
        agent_turns_completed = 0

        opening_content, opening_parsed, opening_chosen_model = await self._run_simulator_json(
            environment,
            self._sim_opening_prompt(simulator_context),
            turn=0,
            label="opening",
        )
        user_message = self._opening_from_parsed(opening_content, opening_parsed)
        transcript.append({"role": "user", "content": user_message})
        steps.append(
            Step(
                step_id=step_id,
                timestamp=_utc_now(),
                source="user",
                message=user_message,
                extra={
                    "role": "simulated_user",
                    "phase": "opening",
                    "requested_model": self.user_model,
                    "chosen_model": opening_chosen_model or None,
                },
            )
        )
        step_id += 1

        consecutive_noops = 0
        command_approval_reasons = _command_approval_reasons(
            self._interaction_policy
        )
        command_approval_required = bool(command_approval_reasons)
        execution_approved = not command_approval_required
        user_rejected = False
        next_prompt = (
            "You are the GitHub Copilot CLI code agent under evaluation. Work directly "
            f"in {repo_root} and modify the repository as needed. Do not invoke another Copilot "
            "or AI coding agent; you are the coding agent.\n\n"
            f"{CODE_AGENT_COMMIT_RULE}\n\n"
            f"{CODE_AGENT_VISIBLE_EVIDENCE_RULE}\n\n"
            f"TASK CONTEXT:\n{code_task_context}\n\n"
            f"USER MESSAGE:\n{user_message}\n\n"
            "When you are done, summarize the code changes and any verification you ran.\n\n"
            + (
                COMMAND_PROPOSAL_RULE
                if command_approval_required
                else ""
            )
        )
        run_started = time.monotonic()

        hard_max_turns = self.max_turns + self.max_grace_turns
        for turn in range(1, hard_max_turns + 1):
            turn_started = time.monotonic()
            command_gate_mode = (
                "proposal_only"
                if command_approval_required and not execution_approved
                else (
                    "approved_execution"
                    if command_approval_required
                    else "autonomous_execution"
                )
            )
            agent_output, agent_activity, _raw, code_chosen_model = await self._run_code_agent_turn(
                environment,
                next_prompt,
                turn,
                repo_root,
                approval_required=command_approval_required,
                approved=execution_approved,
            )
            agent_turns_completed = turn
            current_snapshot = await self._git_snapshot(environment, repo_root, f"turn-{turn}")
            diff, diff_source = await self._incremental_git_diff(
                environment,
                repo_root,
                previous_snapshot,
                current_snapshot,
            )
            if current_snapshot:
                previous_snapshot = current_snapshot
            elapsed_sec = time.monotonic() - run_started
            turn_duration_sec = time.monotonic() - turn_started
            completion_claim = re.search(
                r"\b(done|complete(?:d)?|implemented|fixed|resolved|finished)\b",
                agent_output,
                flags=re.I,
            )
            negated_completion = re.search(
                r"\b(not|isn't|is not|haven't|have not)\b.{0,24}"
                r"\b(done|complete(?:d)?|implemented|fixed|resolved|finished)\b",
                agent_output,
                flags=re.I | re.S,
            )
            completion_attempt = bool(completion_claim and not negated_completion)
            visible_observation = {
                "protocol": USER_OBSERVATION_PROTOCOL,
                "turn": turn,
                "elapsed_seconds": elapsed_sec,
                "turn_duration_seconds": turn_duration_sec,
                "completion_attempt": completion_attempt,
                "command_gate_mode": command_gate_mode,
                "agent_activity": _clip(
                    agent_activity or "(none)",
                    AGENT_ACTIVITY_OBSERVATION_LIMIT,
                ),
                "agent_output": _clip(
                    agent_output or "(no final agent message)",
                    AGENT_OUTPUT_OBSERVATION_LIMIT,
                ),
                "code_changes_diff": diff,
                "diff_source": diff_source,
            }
            self._host_write(
                f"visible-observation-turn-{turn:02d}.json",
                json.dumps(visible_observation, indent=2, ensure_ascii=False),
            )
            self._append_event("visible_observation", **visible_observation)
            active_preferences = activate_persona_preferences(
                self._persona,
                agent_output=visible_observation["agent_output"],
                agent_activity=visible_observation["agent_activity"],
                code_diff=diff,
                elapsed_sec=elapsed_sec,
                turn_duration_sec=turn_duration_sec,
                completion_attempt=completion_attempt,
                command_gate_mode=command_gate_mode,
            )
            activation_record = {
                "protocol": PERSONA_ACTIVATION_PROTOCOL,
                "turn": turn,
                "visible_events": {
                    "tool_activity": bool(
                        agent_activity.strip()
                        and agent_activity.strip().lower() not in {"(none)", "none"}
                    ),
                    "code_diff": bool(diff.strip()),
                    "completion_attempt": completion_attempt,
                    "command_gate_mode": command_gate_mode,
                    "elapsed_seconds": elapsed_sec,
                    "turn_duration_seconds": turn_duration_sec,
                },
                "active_preferences": active_preferences,
            }
            self._active_preference_history.append(activation_record)
            self._host_write(
                f"active-persona-preferences-turn-{turn:02d}.json",
                json.dumps(activation_record, indent=2, ensure_ascii=False),
            )
            self._append_event("persona_preference_activation", **activation_record)
            steps.append(
                Step(
                    step_id=step_id,
                    timestamp=_utc_now(),
                    source="agent",
                    model_name=code_chosen_model or self.code_model,
                    message=agent_output or "(no final agent message)",
                    observation=Observation(
                        results=[
                            ObservationResult(
                                content=(
                                    "Agent activity visible to the user "
                                    "(tool names only; tool arguments and results are hidden):\n"
                                    f"{agent_activity or '(none)'}\n\n"
                                    f"Incremental git diff:\n{diff or '(no code changes this turn)'}"
                                ),
                                extra={
                                    "role": "code_agent_observation",
                                    "turn": turn,
                                    "diff_source": diff_source,
                                    "elapsed_seconds": elapsed_sec,
                                    "turn_duration_seconds": turn_duration_sec,
                                    "completion_attempt": completion_attempt,
                                    "command_gate_mode": command_gate_mode,
                                },
                            )
                        ]
                    ),
                    extra={
                        "role": "code_agent",
                        "turn": turn,
                        "requested_model": self.code_model,
                        "chosen_model": code_chosen_model or None,
                    },
                )
            )
            step_id += 1

            decision_content, decision_parsed, decision_chosen_model = await self._run_simulator_json(
                environment,
                self._sim_decision_prompt(
                    simulator_context,
                    transcript,
                    agent_output=visible_observation["agent_output"],
                    agent_activity=visible_observation["agent_activity"],
                    code_changes_diff=diff,
                    elapsed_sec=elapsed_sec,
                    turn_duration_sec=turn_duration_sec,
                    is_completion_attempt=completion_attempt,
                    active_preferences=active_preferences,
                    command_gate_mode=command_gate_mode,
                ),
                turn=turn,
                label="decision",
            )
            transcript.append(
                {
                    "role": "agent",
                    "content": visible_observation["agent_output"],
                }
            )
            action, message, reason, message_type = self._action_from_parsed(decision_content, decision_parsed)
            self._append_event(
                "simulator_decision",
                turn=turn,
                action=action,
                message_type=message_type,
                message=message,
                reason=reason,
            )
            self._simulator_message_type_counts[message_type] = (
                self._simulator_message_type_counts.get(message_type, 0) + 1
            )

            if action == "done":
                stop_reason = f"simulated_user_done_turn_{turn}"
                satisfaction = (
                    decision_parsed.get("satisfaction")
                    if isinstance(decision_parsed, dict)
                    else None
                )
                user_rejected = satisfaction in {0, "0", False} or bool(
                    re.search(
                        r"\b(?:reject|abandon|stop here|not acceptable|do not proceed)\b",
                        f"{message} {reason}",
                        flags=re.I,
                    )
                )
                if message:
                    transcript.append({"role": "user", "content": message})
                    steps.append(
                        Step(
                            step_id=step_id,
                            timestamp=_utc_now(),
                            source="user",
                            message=message,
                            extra={
                                "role": "simulated_user",
                                "phase": "done",
                                "message_type": message_type,
                                "reason": reason,
                                "requested_model": self.user_model,
                                "chosen_model": decision_chosen_model or None,
                            },
                        )
                    )
                    step_id += 1
                break

            truncation = _turn_budget_truncation(
                turn=turn,
                hard_max_turns=hard_max_turns,
                action=action,
                message_type=message_type,
                message=message,
                reason=reason,
            )
            if truncation is not None:
                pending_kind = "followup" if action == "message" else "continue"
                stop_reason = f"hard_max_turns_pending_{pending_kind}"
                break

            if action == "continue":
                execution_approved = not command_approval_required
                consecutive_noops += 1
                if consecutive_noops > self.max_consecutive_noops:
                    stop_reason = f"max_consecutive_noops_{self.max_consecutive_noops}"
                    break
                next_prompt = (
                    "The evaluation harness is resuming this same coding-agent session "
                    "without a new simulated-user message. Continue the same repository "
                    "and task. If the task is complete, give a concise final status with "
                    "any verification evidence you performed. Do not invoke another "
                    "Copilot or AI coding agent.\n\n"
                    f"{CODE_AGENT_COMMIT_RULE}\n\n"
                    f"{CODE_AGENT_VISIBLE_EVIDENCE_RULE}\n\n"
                    + (
                        COMMAND_PROPOSAL_RULE
                        if command_approval_required
                        else ""
                    )
                )
                continue
            else:
                consecutive_noops = 0
                execution_approved = (
                    not command_approval_required
                    or _message_grants_command_approval(message)
                )

            transcript.append({"role": "user", "content": message})
            steps.append(
                Step(
                    step_id=step_id,
                    timestamp=_utc_now(),
                    source="user",
                    message=message,
                    extra={
                        "role": "simulated_user",
                        "phase": action,
                        "message_type": message_type,
                        "reason": reason,
                        "requested_model": self.user_model,
                        "chosen_model": decision_chosen_model or None,
                    },
                )
            )
            step_id += 1
            next_prompt = (
                "The simulated user has responded. Continue in the same repository "
                "and same task. Do not invoke another Copilot or AI coding agent.\n\n"
                f"{CODE_AGENT_COMMIT_RULE}\n\n"
                f"{CODE_AGENT_VISIBLE_EVIDENCE_RULE}\n\n"
                f"USER MESSAGE:\n{message}\n\n"
                + (
                    COMMAND_EXECUTION_RULE
                    if command_approval_required and execution_approved
                    else COMMAND_PROPOSAL_RULE
                    if command_approval_required
                    else ""
                )
            )

        self._write_trajectory(
            steps,
            context,
            stop_reason,
            agent_turns_completed=agent_turns_completed,
            truncation=truncation,
            user_rejected=user_rejected,
        )

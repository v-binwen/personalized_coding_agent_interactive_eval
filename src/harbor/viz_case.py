#!/usr/bin/env python3
"""viz_case.py — turn a Harbor persona job into a self-contained HTML viewer.

A single Harbor persona "case" is recorded across THREE layers:

  1. Harbor    (<trial>/result.json)      reward, per-phase timing, tokens, cost,
                                           agent versions, persona/copilot model.
  2. Persona   (claude-code session jsonl) the human-personality driver: its
                                           reasoning + the `copilot -p "..."`
                                           commands it issues.
  3. Copilot   (tool-results/*.txt blob)   the Copilot CLI's OWN event stream it
                                           recorded while being driven: the
                                           instruction it received, its reasoning,
                                           the tools it ran, its final answer.

This script stitches all three into ONE interactive, self-contained .html per job
(no server, no external assets — double-click to open). It is GENERIC: point it at
any `data/jobs/<job>` dir and it renders every trial inside.

Usage:
    python src/harbor/viz_case.py                     # newest job under jobs/
    python src/harbor/viz_case.py <job-dir>           # a specific job dir
    python src/harbor/viz_case.py <job-dir> -o out.html
"""
import argparse
import glob
import html
import json
import os
import re
from datetime import datetime
from pathlib import Path

JOBS_DIR = Path(__file__).parent / "jobs"

# ---- persona look-up: emoji + blurb keyed off the task/member name ------------
PERSONA_STYLE = {
    "grumpy":      ("😤", "Marcus — grumpy senior", "#e0533d"),
    "beginner":    ("🌱", "Priya — eager junior",   "#3aa675"),
    "adversarial": ("🕵️", "Dana — red-team QA",     "#7a5cc7"),
}
DEFAULT_STYLE = ("🧑‍💻", "Persona", "#4a78c2")


def persona_style(name: str):
    for key, val in PERSONA_STYLE.items():
        if key in name.lower():
            return val
    return DEFAULT_STYLE


# ---- low-level parsing --------------------------------------------------------
def _ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def _dur(a, b):
    a, b = _ts(a), _ts(b)
    return (b - a).total_seconds() if a and b else None


def text_of(content):
    """Flatten an Anthropic-style content list to (text, tool_uses)."""
    if isinstance(content, str):
        return content, []
    text_parts, tools = [], []
    for p in content if isinstance(content, list) else []:
        if not isinstance(p, dict):
            continue
        t = p.get("type")
        if t == "text":
            text_parts.append(p.get("text", ""))
        elif t == "tool_use":
            tools.append({"name": p.get("name"), "input": p.get("input", {})})
        elif t == "tool_result":
            c = p.get("content", "")
            if isinstance(c, list):
                c = "".join(x.get("text", "") for x in c if isinstance(x, dict))
            text_parts.append(str(c))
    return "\n".join(text_parts).strip(), tools


COPILOT_RE = re.compile(r"copilot\s+-p\s+", re.I)
# tokens that mark a copilot CLI json event stream (used to find it inline in the
# claude-code transcript). Not just user.message — newer runs only emit assistant.*.
COPILOT_HALLMARKS = ('"user.message"', '"assistant.message"', '"assistant.message_delta"',
                     '"premiumRequests"', '"tool.execution_start"')


def parse_persona(trial: Path):
    """The claude-code driver transcript -> ordered list of turns."""
    jsonls = glob.glob(str(trial / "agent/sessions/**/[!.]*.jsonl"), recursive=True)
    turns = []
    if not jsonls:
        return turns
    for line in open(jsonls[0]):
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("type") not in ("user", "assistant"):
            continue
        msg = e.get("message", {})
        body, tools = text_of(msg.get("content", ""))
        role = msg.get("role", e["type"])
        # Mark Bash tool_uses that shell out to copilot — these ARE the persona
        # "speaking to" Copilot in character.
        for tl in tools:
            cmd = ""
            if tl.get("name") in ("Bash", "shell"):
                cmd = str(tl.get("input", {}).get("command", ""))
            tl["is_copilot_call"] = bool(COPILOT_RE.search(cmd))
            tl["cmd"] = cmd
        if not body and not tools:
            continue
        turns.append({"role": role, "text": body, "tools": tools})
    return turns


def _normalize_copilot_events(events):
    """Normalize one copilot CLI event stream into (kind, payload) rows.
    Returns (rows, usage) where usage = the final result.usage dict (premiumRequests,
    codeChanges, durations) — the only cost signal copilot exposes (no token counts)."""
    # A copilot stream is identified by any of its hallmark event types. Older runs
    # emit `user.message`; newer ones may only have assistant.*/result/tool.* (and
    # stream text as assistant.message_delta). Requiring user.message dropped those.
    types = {e.get("type") for e in events}
    hallmarks = {"user.message", "assistant.message", "assistant.message_delta",
                 "assistant.reasoning", "tool.execution_start", "result"}
    if not (types & hallmarks):
        return None, None  # not a copilot trajectory
    # Reassemble streamed assistant text from its deltas, keyed by messageId, so the
    # final assistant.message (if any) or the stitched deltas show full content.
    delta_buf = {}
    for e in events:
        if e.get("type") == "assistant.message_delta":
            d = e.get("data", {}) or {}
            mid = d.get("messageId", "")
            delta_buf[mid] = delta_buf.get(mid, "") + str(d.get("deltaContent", ""))
    norm, usage = [], {}
    emitted_delta = set()
    for e in events:
        t, d = e.get("type"), e.get("data", {}) or {}
        if t == "assistant.message_delta":
            mid = d.get("messageId", "")
            # emit the stitched message once, when we first see this id's deltas, IF
            # there's no corresponding full assistant.message later
            if mid not in emitted_delta and not any(
                    ev.get("type") == "assistant.message" and (ev.get("data") or {}).get("messageId") == mid
                    for ev in events):
                emitted_delta.add(mid)
                full = delta_buf.get(mid, "").strip()
                if full:
                    norm.append(("message", full))
            continue
        if t == "user.message":
            norm.append(("instruction", str(d.get("content") or d.get("text", ""))))
        elif t == "assistant.reasoning":
            txt = d.get("text") or d.get("content", "")
            if txt:
                norm.append(("reasoning", str(txt)))
        elif t == "assistant.message":
            txt = d.get("text") or d.get("content", "")
            if isinstance(txt, list):
                txt = "".join(x.get("text", "") for x in txt if isinstance(x, dict))
            if str(txt).strip():
                norm.append(("message", str(txt).strip()))
            # copilot DOES expose output tokens — per assistant.message (not in result.usage).
            ot = d.get("outputTokens")
            if isinstance(ot, (int, float)):
                usage["outputTokens"] = usage.get("outputTokens", 0) + ot
            # copilot tool requests live inline on the assistant message
            for tr in (d.get("toolRequests") or []):
                norm.append(("tool", {"name": tr.get("name"), "input": tr.get("arguments", {})}))
        elif t == "tool.execution_start":
            norm.append(("tool", {"name": d.get("name"), "input": d.get("input", {})}))
        elif t == "tool.execution_complete":
            r = d.get("result") or {}
            out = (r.get("content") if isinstance(r, dict) else None) or d.get("output") or ""
            norm.append(("tool_result", {"text": str(out), "ok": d.get("success", True),
                                         "diff": (r.get("detailedContent") if isinstance(r, dict) else None)}))
        elif t == "result":
            # merge result.usage (premiumRequests/codeChanges) onto the token tally we
            # accumulated from assistant.message events — don't clobber outputTokens.
            usage = {**usage, **(e.get("usage") or d.get("usage") or {})}
            norm.append(("result", {"exitCode": e.get("exitCode"), **usage}))
    return norm, usage


def parse_copilot(trial: Path):
    """Every Copilot CLI session this trial ran. Returns list of {rows, usage}.

    Primary source: the claude-code agent's tool-result blobs (large copilot outputs
    get spilled to tool-results/*.txt). Fallback: small copilot outputs stay INLINE in
    the agent jsonl tool_result — we recover those so short runs aren't shown as empty.
    """
    sessions = []
    seen_signatures = set()

    # 1) spilled blobs
    blobs = glob.glob(str(trial / "agent/sessions/**/tool-results/*.txt"), recursive=True)
    for blob in sorted(blobs):
        events = []
        for line in open(blob):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except Exception:
                continue
        rows, usage = _normalize_copilot_events(events)
        if rows is None:
            continue
        sig = next((p for k, p in rows if k == "instruction"), None)
        seen_signatures.add(sig)
        sessions.append({"rows": rows, "usage": usage})

    # 2) inline fallback: scan agent jsonl tool_result strings for embedded event streams
    for jl in glob.glob(str(trial / "agent/sessions/**/[!.]*.jsonl"), recursive=True):
        for line in open(jl):
            try:
                rec = json.loads(line)
            except Exception:
                continue
            # Pull the tool_result string that carries the copilot event stream, then
            # test hallmarks on the RAW content (not json.dumps(rec) — that escapes the
            # inner quotes to \" so '"assistant.message"' would never match).
            content = _extract_tool_result_text(rec)
            if not content or not any(h in content for h in COPILOT_HALLMARKS):
                continue
            events = []
            for ln in content.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    events.append(json.loads(ln))
                except Exception:
                    continue
            rows, usage = _normalize_copilot_events(events)
            if rows is None:
                continue
            sig = next((p for k, p in rows if k == "instruction"), None)
            if sig in seen_signatures:
                continue  # already captured via a blob
            seen_signatures.add(sig)
            sessions.append({"rows": rows, "usage": usage})
    return sessions


def _extract_tool_result_text(rec):
    """Dig the textual tool_result content out of a claude-code jsonl record."""
    msg = rec.get("message") or {}
    content = msg.get("content")
    chunks = []
    if isinstance(content, list):
        for c in content:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_result":
                inner = c.get("content")
                if isinstance(inner, list):
                    chunks += [x.get("text", "") for x in inner if isinstance(x, dict)]
                elif isinstance(inner, str):
                    chunks.append(inner)
    elif isinstance(content, str):
        chunks.append(content)
    return "\n".join(chunks)


def parse_trial(trial: Path):
    res = json.loads((trial / "result.json").read_text())
    vr = res.get("verifier_result") or {}
    reward = vr.get("rewards", {}).get("reward")
    # eval.py fills a per-dimension satisfaction questionnaire (1-5 + reason per rubric key).
    # Fall back to the standalone verifier/questionnaire.json if not inlined in result.json.
    questionnaire = vr.get("questionnaire") or {}
    if not questionnaire:
        qf = trial / "verifier" / "questionnaire.json"
        if qf.exists():
            try:
                questionnaire = json.loads(qf.read_text())
            except Exception:
                questionnaire = {}
    self_evaluation = vr.get("self_evaluation") or {}
    if not self_evaluation:
        sf = trial / "verifier" / "self_evaluation.json"
        if sf.exists():
            try:
                self_evaluation = json.loads(sf.read_text())
            except Exception:
                self_evaluation = {}
    ar = res.get("agent_result") or {}
    cfg_agent = (res.get("config") or {}).get("agent") or {}
    phases = {
        "env":      _dur(*(res.get("environment_setup") or {}).get("started_at"  ) and
                          (res["environment_setup"]["started_at"], res["environment_setup"]["finished_at"]) or (None, None)),
        "setup":    _dur((res.get("agent_setup") or {}).get("started_at"), (res.get("agent_setup") or {}).get("finished_at")),
        "agent":    _dur((res.get("agent_execution") or {}).get("started_at"), (res.get("agent_execution") or {}).get("finished_at")),
        "verifier": _dur((res.get("verifier") or {}).get("started_at"), (res.get("verifier") or {}).get("finished_at")),
    }
    persona_turns = parse_persona(trial)
    copilot_sessions = parse_copilot(trial)
    trajectory = {}
    trajectory_steps = []
    trajectory_extra = {}
    tf = trial / "agent" / "trajectory.json"
    if tf.exists():
        try:
            trajectory = json.loads(tf.read_text())
            trajectory_steps = trajectory.get("steps") or []
            trajectory_extra = (trajectory.get("final_metrics") or {}).get("extra") or {}
        except Exception:
            trajectory = {}
            trajectory_steps = []
            trajectory_extra = {}
    trajectory_model_calls = trajectory_extra.get("copilot_model_calls") or []
    trajectory_user_turns = sum(1 for s in trajectory_steps if s.get("source") == "user")
    trajectory_agent_turns = sum(1 for s in trajectory_steps if s.get("source") == "agent")
    n_copilot_calls = sum(
        1 for tn in persona_turns for tl in tn["tools"] if tl.get("is_copilot_call")
    ) or len(trajectory_model_calls)

    # Task + environment snapshot (run_persona copies these into <trial>/task/).
    task_dir = trial / "task"
    task_instruction = _read_text(task_dir / "instruction.md")
    dockerfile = _read_text(task_dir / "Dockerfile")
    task_meta = _parse_task_toml(task_dir / "task.toml")
    injected_persona = _read_text(task_dir / "persona.txt")  # actual DB/file persona, if any
    # the full satisfaction-grading process (judge prompt + raw reply), if eval.py saved it
    grading = {}
    gf = trial / "verifier" / "grading.json"
    if gf.exists():
        try:
            grading = json.loads(gf.read_text())
        except Exception:
            grading = {}
    persona_salience = (
        trajectory_extra.get("persona_salience")
        or grading.get("persona_salience")
        or []
    )
    if not persona_salience:
        sf = trial / "agent" / "persona-salience.json"
        if sf.exists():
            try:
                persona_salience = json.loads(sf.read_text())
            except Exception:
                persona_salience = []
    environment = (res.get("config") or {}).get("environment") or {}
    verifier_result = res.get("verifier_result") or {}

    # Aggregate the SUT (Copilot) cost across all its sessions. Copilot exposes NO
    # token counts — only premiumRequests + code-change stats — so the driver/SUT
    # cost panels are intentionally asymmetric.
    cu = {"premiumRequests": 0.0, "linesAdded": 0, "linesRemoved": 0,
          "files": [], "apiMs": 0, "outputTokens": 0, "n_sessions": len(copilot_sessions)}
    for s in copilot_sessions:
        u = s.get("usage") or {}
        cu["premiumRequests"] += u.get("premiumRequests") or 0
        cu["outputTokens"] += u.get("outputTokens") or 0   # copilot's per-message output tokens
        cc = u.get("codeChanges") or {}
        cu["linesAdded"] += cc.get("linesAdded") or 0
        cu["linesRemoved"] += cc.get("linesRemoved") or 0
        for f in (cc.get("filesModified") or []):
            if f not in cu["files"]:
                cu["files"].append(f)
        cu["apiMs"] += u.get("totalApiDurationMs") or 0

    return {
        "name": res.get("task_name", trial.name),
        "trial_name": res.get("trial_name", trial.name),
        "dir": trial,                       # the trial's own subdir (for per-case html)
        "reward": reward,
        "questionnaire": questionnaire,
        "self_evaluation": self_evaluation,
        "grading": grading,
        "persona_salience": persona_salience,
        "tokens": {
            "input": ar.get("n_input_tokens"),
            "cached": ar.get("n_cache_tokens"),
            "output": ar.get("n_output_tokens"),
            "cost": ar.get("cost_usd"),
        },
        "copilot_usage": cu,
        "injected_persona": injected_persona,
        "task_instruction": task_instruction,
        "task_meta": task_meta,
        "dockerfile": dockerfile,
        "environment": environment,
        "models": {
            "persona": cfg_agent.get("model_name") or (trajectory.get("agent") or {}).get("model_name"),
            "copilot": (cfg_agent.get("env") or {}).get("COPILOT_MODEL") or trajectory_extra.get("code_model"),
        },
        "agent_version": (res.get("agent_info") or {}).get("version"),
        "phases": phases,
        "total": _dur(res.get("started_at"), res.get("finished_at")),
        "n_persona_turns": len(persona_turns) or trajectory_user_turns,
        "n_copilot_calls": n_copilot_calls,
        "n_copilot_sessions": len(copilot_sessions) or trajectory_agent_turns,
        "persona_turns": persona_turns,
        "copilot_sessions": copilot_sessions,
        "trajectory_steps": trajectory_steps,
        "trajectory_extra": trajectory_extra,
        "copilot_model_calls": trajectory_model_calls,
        "interaction_evaluation": {
            "evaluation_eligible": verifier_result.get("evaluation_eligible"),
            "evaluation_exclusion_reason": verifier_result.get("evaluation_exclusion_reason"),
            "trajectory_experience_score": verifier_result.get("trajectory_experience_score"),
            "atomic_criteria_score_self": verifier_result.get(
                "atomic_criteria_score_self"
            ),
            "persona_preference_score_self": verifier_result.get(
                "persona_preference_score_self"
            ),
            "atomic_criteria_score_independent": verifier_result.get(
                "atomic_criteria_score_independent"
            ),
            "persona_preference_score_independent": verifier_result.get(
                "persona_preference_score_independent"
            ),
            "independent_predicted_satisfaction_score": verifier_result.get(
                "independent_predicted_satisfaction_score"
            ),
            "independent_predicted_task_success_score": _task_success_score(
                verifier_result,
                "independent_predicted_task_success_score",
                ("independent_predicted_issue_resolution_score",),
            ),
            "user_perceived_task_success_score": _task_success_score(
                verifier_result,
                "user_perceived_task_success_score",
                (
                    "user_perceived_issue_resolution_score",
                    "perceived_task_completion_score",
                ),
            ),
            "overall_satisfaction_score": verifier_result.get(
                "overall_satisfaction_score"
            ),
            "terminal_acceptance_score": verifier_result.get("terminal_acceptance_score"),
            "diagnostic_trajectory_experience_score": verifier_result.get(
                "diagnostic_trajectory_experience_score"
            ),
            "diagnostic_user_perceived_task_success_score": _task_success_score(
                verifier_result,
                "diagnostic_user_perceived_task_success_score",
                (
                    "diagnostic_user_perceived_issue_resolution_score",
                    "diagnostic_perceived_task_completion_score",
                ),
            ),
            "diagnostic_overall_satisfaction": verifier_result.get(
                "diagnostic_overall_satisfaction"
            ),
            "diagnostic_terminal_acceptance": verifier_result.get(
                "diagnostic_terminal_acceptance"
            ),
        },
    }


def _task_success_score(
    verifier: dict, key: str, legacy_keys: tuple[str, ...]
) -> int | None:
    score = verifier.get(key)
    if isinstance(score, int) and 1 <= score <= 5:
        return score
    for legacy_key in legacy_keys:
        legacy_score = verifier.get(legacy_key)
        if legacy_score in (0, 1):
            return 5 if legacy_score == 1 else 1
    return None


def _read_text(p: Path) -> str:
    try:
        return p.read_text() if p.exists() else ""
    except Exception:
        return ""


def _parse_task_toml(p: Path) -> dict:
    """Pull description/difficulty/category out of a task.toml without a toml dep."""
    out = {"description": "", "difficulty": "", "category": ""}
    txt = _read_text(p)
    if not txt:
        return out
    try:
        import tomllib
        d = tomllib.loads(txt)
        out["description"] = (d.get("task") or {}).get("description", "")
        meta = d.get("metadata") or {}
        out["difficulty"] = meta.get("difficulty", "")
        out["category"] = meta.get("category", "")
        return out
    except Exception:
        pass
    for line in txt.splitlines():
        line = line.strip()
        for key in ("description", "difficulty", "category"):
            if line.startswith(f"{key} ") or line.startswith(f"{key}="):
                v = line.split("=", 1)[-1].strip().strip('"').strip("'")
                if v and not out[key]:
                    out[key] = v
    return out


# ---- HTML rendering -----------------------------------------------------------
def esc(s):
    return html.escape(str(s)) if s is not None else ""


def trunc(s, n=4000):
    s = str(s)
    return s if len(s) <= n else s[:n] + f"\n… (+{len(s)-n} chars)"


def reward_badge(r):
    if r is None:
        return '<span class="badge gray">n/a</span>'
    if r >= 1.0:
        return '<span class="badge pass">✓ PASS · 1.0</span>'
    if r <= 0.0:
        return '<span class="badge fail">✗ FAIL · 0.0</span>'
    return f'<span class="badge partial">◐ {r:.2f}</span>'


def render_questionnaire(q, reward=None):
    """Render eval.py's per-dimension satisfaction questionnaire as a metrics table.

    q = {dim: {"score": 1-5, "reason": "..."}}. Shows each rubric dimension's 1-5 score as a
    filled bar + the judge's one-line reason, and the normalized mean as the satisfaction reward.
    """
    if not isinstance(q, dict) or not q:
        return '<div class="q-empty">— no rubric questionnaire (eval.py not run yet?) —</div>'
    rows = []
    scores = []
    for dim, cell in q.items():
        if isinstance(cell, dict):
            sc, reason = cell.get("score"), cell.get("reason", "")
        else:
            sc, reason = cell, ""
        try:
            scv = int(sc); scores.append(scv)
        except (TypeError, ValueError):
            scv = None
        pct = (scv / 5 * 100) if scv else 0
        cls = "q-hi" if (scv or 0) >= 4 else ("q-mid" if (scv or 0) == 3 else "q-lo")
        rows.append(
            f'<tr><td class="q-dim">{esc(dim)}</td>'
            f'<td class="q-bar-c"><div class="q-bar {cls}" style="width:{pct:.0f}%"></div>'
            f'<span class="q-sc">{esc(scv) if scv is not None else "?"}/5</span></td>'
            f'<td class="q-reason">{esc(reason)}</td></tr>'
        )
    mean5 = (sum(scores) / len(scores)) if scores else None
    if isinstance(reward, (int, float)):
        weighted5 = 1 + 4 * float(reward)
        summary = f'<span class="q-mean">satisfaction {float(reward):.3f} ({weighted5:.2f}/5 weighted)</span>'
    elif mean5 is not None:
        summary = f'<span class="q-mean">satisfaction {(mean5-1)/4:.3f} ({mean5:.2f}/5)</span>'
    else:
        summary = ""
    return (f'<div class="qbox"><div class="q-h">📋 Satisfaction questionnaire '
            f'<span class="muted">(simulated user rates each rubric dimension 1–5)</span> {summary}</div>'
            f'<table class="qt">{"".join(rows)}</table></div>')


def render_self_evaluation(self_eval):
    if not isinstance(self_eval, dict) or not self_eval:
        return ""
    labels = {
        "persona_priorities": "Persona priorities",
        "satisfied_by": "Satisfied by",
        "friction_or_unmet_needs": "Friction / unmet needs",
        "correctness_vs_satisfaction": "Correctness vs satisfaction",
    }
    rows = []
    for key, label in labels.items():
        val = self_eval.get(key)
        if val:
            rows.append(
                f'<tr><td class="q-dim">{esc(label)}</td>'
                f'<td class="q-reason">{esc(val)}</td></tr>'
            )
    if not rows:
        for key, val in self_eval.items():
            rows.append(
                f'<tr><td class="q-dim">{esc(key)}</td>'
                f'<td class="q-reason">{esc(val)}</td></tr>'
            )
    return (
        '<div class="qbox self-eval"><div class="q-h">Same Simulated User Self-Evaluation '
        '<span class="muted">(judge re-enters the interacting persona)</span></div>'
        f'<table class="qt">{"".join(rows)}</table></div>'
    )


def render_salience(items):
    if not items:
        return '<div class="muted" style="margin-top:10px">No task-specific persona salience recorded for this run.</div>'
    rows = []
    for item in items:
        rows.append(
            f'<tr><td class="q-dim"><code>{esc(item.get("key"))}</code></td>'
            f'<td>{esc(item.get("value"))}</td>'
            f'<td>{esc(item.get("source"))}</td>'
            f'<td class="q-reason">{esc(item.get("behavior"))}</td></tr>'
        )
    return (
        '<div class="df-h">Task-Salient Persona Traits</div>'
        '<table class="qt salience-table">'
        '<tr><th>trait</th><th>value</th><th>source</th><th>expected behavior</th></tr>'
        f'{"".join(rows)}</table>'
    )


def fmt_secs(s):
    return f"{s:.1f}s" if isinstance(s, (int, float)) else "—"


def fmt_int(n):
    return f"{n:,}" if isinstance(n, (int, float)) else "—"


def render_persona_bubble(turn):
    """A turn from the claude-code DRIVER transcript. Three kinds:
      - assistant text/commands  -> the persona "speaking" (right, green bubble)
      - a shell command's OUTPUT (tool_result) -> a system/output line (left, grey)
      - the very first user message -> the task brief (handled by the caller)
    """
    role = turn["role"]
    is_output = role != "assistant" and not turn["text"].strip().startswith(("# Persona", "# Task", "# Your", "# The Task"))
    body = []
    if turn["text"]:
        body.append(f'<div class="msg-text">{esc(trunc(turn["text"], 3000))}</div>')
    for tl in turn["tools"]:
        if tl.get("is_copilot_call"):
            body.append(
                '<div class="copilot-call"><span class="cc-tag">→ drives Copilot CLI</span>'
                f'<pre class="code">{esc(trunc(tl["cmd"], 2000))}</pre></div>'
            )
        elif tl.get("cmd"):
            body.append(f'<div class="bash"><span class="b-tag">$ shell</span><pre class="code">{esc(trunc(tl["cmd"], 1200))}</pre></div>')
        else:
            body.append(
                f'<div class="bash"><span class="b-tag">⚙ {esc(tl.get("name"))}</span>'
                f'<pre class="code">{esc(trunc(json.dumps(tl.get("input", {}), ensure_ascii=False), 1200))}</pre></div>'
            )
    if not body:
        return ""
    if is_output:
        # a shell command's output — system/terminal line, left side, neutral
        return (f'<div class="bubble-row left"><div class="avatar av-sys">⌨️</div>'
                f'<div class="bub-wrap"><div class="b-name">shell output</div>'
                f'<div class="bubble sys-b">{"".join(body)}</div></div></div>')
    # the persona is "me" — right side, green bubble (WeChat-style)
    label = "🗣️ persona" if role == "assistant" else "📋 task brief"
    return (f'<div class="bubble-row right">'
            f'<div class="bub-wrap"><div class="b-name">{label}</div>'
            f'<div class="bubble drv-b">{"".join(body)}</div></div>'
            f'<div class="avatar av-drv">🧑</div></div>')


def _diff_html(diff):
    """Colorize a unified diff string (green +, red -)."""
    lines = []
    for ln in str(diff).splitlines():
        cls = "d-add" if ln.startswith("+") else ("d-del" if ln.startswith("-") else "d-ctx")
        lines.append(f'<span class="{cls}">{esc(ln)}</span>')
    return f'<pre class="code diff">{chr(10).join(lines)}</pre>'


def render_copilot_bubble(rows, idx):
    """Left-aligned bubble group = the Copilot CLI (SUT) responding — like the other
    party in a chat app."""
    inner = []
    for kind, payload in rows:
        if kind == "instruction":
            inner.append(f'<div class="cp-row cp-instr"><span class="cp-tag">📥 instruction received</span>'
                         f'<div class="msg-text dim">{esc(trunc(payload, 1500))}</div></div>')
        elif kind == "reasoning":
            inner.append(f'<div class="cp-row cp-reason"><span class="cp-tag">💭 reasoning</span>'
                         f'<div class="msg-text dim">{esc(trunc(payload, 1500))}</div></div>')
        elif kind == "message":
            inner.append(f'<div class="cp-row cp-msg"><span class="cp-tag">🤖 says</span>'
                         f'<div class="msg-text">{esc(trunc(payload, 2500))}</div></div>')
        elif kind == "tool":
            inner.append(f'<div class="cp-row cp-tool"><span class="cp-tag">🔧 {esc(payload.get("name"))}</span>'
                         f'<pre class="code">{esc(trunc(json.dumps(payload.get("input", {}), ensure_ascii=False), 1400))}</pre></div>')
        elif kind == "tool_result":
            txt = payload.get("text", "") if isinstance(payload, dict) else str(payload)
            diff = payload.get("diff") if isinstance(payload, dict) else None
            ok = payload.get("ok", True) if isinstance(payload, dict) else True
            tag = "↳ result" + ("" if ok else " ✗")
            piece = f'<div class="cp-row cp-toolres"><span class="cp-tag">{tag}</span>'
            if txt.strip():
                piece += f'<pre class="code">{esc(trunc(txt, 1200))}</pre>'
            if diff:
                piece += _diff_html(trunc(diff, 2000))
            inner.append(piece + '</div>')
        elif kind == "result":
            inner.append(f'<div class="cp-row cp-result"><span class="cp-tag">✅ session done</span>'
                         f'<pre class="code">{esc(trunc(json.dumps(payload, ensure_ascii=False, indent=1), 800))}</pre></div>')
    return (f'<div class="bubble-row left">'
            f'<div class="avatar av-sut">🤖</div>'
            f'<div class="bub-wrap"><div class="b-name">Copilot CLI</div>'
            f'<div class="bubble sut-b">{"".join(inner)}</div></div></div>')


def render_copilot_textmode(tl):
    """Fallback bubble for copilot runs that produced plain text (no --output-format json)."""
    cmd = trunc(tl.get("cmd", ""), 1500)
    return (f'<div class="bubble-row left">'
            f'<div class="avatar av-sut">🤖</div>'
            f'<div class="bub-wrap"><div class="b-name">Copilot CLI <span class="muted">text mode</span></div>'
            f'<div class="bubble sut-b textmode">'
            f'<div class="cp-row cp-tool"><span class="cp-tag">$ command</span><pre class="code">{esc(cmd)}</pre></div>'
            f'<div class="tm-note">This call ran without <code>--output-format json</code>, so only plain '
            f'text output was emitted; the structured reasoning/tool trail isn\'t available.</div>'
            f'</div></div></div>')


def render_trial(t):
    emoji, blurb, color = persona_style(t["name"])
    short = t["name"].split("/")[-1]
    meta = t.get("task_meta") or {}

    # --- collapsible sections ---
    chips = "".join(
        f'<span class="chip">{esc(k)}: {esc(v)}</span>'
        for k, v in (("difficulty", meta.get("difficulty")), ("category", meta.get("category")))
        if v
    )
    desc = f'<div class="task-desc">{esc(meta.get("description"))}</div>' if meta.get("description") else ""
    task_body = chips + desc + _md_block(t.get("task_instruction"))
    task_sum = esc(meta.get("description") or short)

    env_sum = (esc((t["environment"] or {}).get("type", "")) or "docker") if isinstance(t.get("environment"), dict) else ""
    injected = t.get("injected_persona")
    persona_card = (f'<div class="persona-card"><span class="emoji">{emoji}</span>'
                    f'<div><div class="blurb">{esc(blurb)}</div>'
                    f'<div class="muted">model: <code>{esc(t["models"]["persona"])}</code> · '
                    f'claude-code v{esc(t["agent_version"])}</div></div></div>')
    if injected:
        # the ACTUAL persona injected this run (from a DB / file / seed)
        persona_sum = esc(_persona_headline(injected))
        persona_body = (persona_card +
                        render_salience(t.get("persona_salience") or []) +
                        '<div class="df-h">Injected persona (system prompt)</div>' +
                        f'<pre class="code persona-sp">{esc(injected)}</pre>')
    else:
        persona_sum = esc(blurb) + ' <span class="muted">(task built-in)</span>'
        persona_body = (
            persona_card
            + render_salience(t.get("persona_salience") or [])
            + '<div class="muted" style="margin-top:8px">This case used the task template\'s built-in persona (no DB/file persona injected).</div>'
        )

    if t.get("trajectory_steps"):
        user_calls = [c for c in t.get("copilot_model_calls", []) if c.get("role") == "user_simulator"]
        code_calls = [c for c in t.get("copilot_model_calls", []) if c.get("role") == "code_agent"]
        stats_sum = f'{len(user_calls)} simulator calls · {len(code_calls)} code-agent calls'
        chat_sum = f'{len(t["trajectory_steps"])} trajectory steps · {fmt_int(t["n_copilot_calls"])} Copilot calls'
    else:
        stats_sum = (f'{fmt_int(t["tokens"]["input"])} in · {fmt_int(t["tokens"]["output"])} out tok (driver) · '
                     f'{fmt_int(t["n_copilot_calls"])} copilot calls')
        chat_sum = f'{fmt_int(t["n_persona_turns"])} persona turns ↔ {fmt_int(t["n_copilot_sessions"])} copilot sessions'

    q = t.get("questionnaire")
    sat_sum = _sat_summary(q, t.get("reward"))
    satisfaction_body = render_self_evaluation(t.get("self_evaluation")) + render_questionnaire(q, t.get("reward"))

    sections = (
        _section("📋 Task", task_sum, task_body, open_=True) +
        _section("🖥️ Environment", env_sum, render_env(t), open_=True) +
        _section("🧑 Persona", persona_sum, persona_body, open_=bool(injected)) +
        _section("📊 Stats — driver vs SUT", stats_sum, render_stats(t), open_=True) +
        _section("💬 Conversation", chat_sum, render_conversation(t), open_=True) +
        _section("✅ Satisfaction", sat_sum, satisfaction_body, open_=bool(isinstance(q, dict) and q))
    )

    return f"""
    <section class="case" style="--accent:{color}">
      <header class="case-h">
        <div class="case-id"><span class="emoji">{emoji}</span>
          <div><div class="blurb">{esc(blurb)}</div><div class="taskname">{esc(short)}</div></div>
        </div>
        {reward_badge(t['reward'])}
      </header>
      {sections}
    </section>"""


def _persona_headline(sp):
    """First 'You are ...' line of a rendered persona system prompt, for the section summary."""
    for line in str(sp).splitlines():
        line = line.strip()
        if line.lower().startswith("you are"):
            return trunc(line.rstrip("."), 90)
    return trunc(str(sp).strip().splitlines()[0] if sp.strip() else "injected persona", 90)


def _sat_summary(q, reward=None):
    if isinstance(reward, (int, float)):
        return f'satisfaction {float(reward):.2f} ({1 + 4 * float(reward):.1f}/5 weighted)'
    if not isinstance(q, dict) or not q:
        return '<span class="muted">no questionnaire</span>'
    scores = []
    for cell in q.values():
        sc = cell.get("score") if isinstance(cell, dict) else cell
        try:
            scores.append(int(sc))
        except (TypeError, ValueError):
            pass
    if not scores:
        return ""
    m = sum(scores) / len(scores)
    return f'satisfaction {(m-1)/4:.2f} ({m:.1f}/5)'


def _section(title, summary, body, open_=False):
    """A collapsible <details> section with a clickable header + collapsed-state summary."""
    op = " open" if open_ else ""
    sm = f'<span class="sec-sum">{summary}</span>' if summary else ""
    return (f'<details class="sec"{op}><summary class="sec-h">'
            f'<span class="sec-t">{title}</span>{sm}</summary>'
            f'<div class="sec-b">{body}</div></details>')


def _md_block(text):
    """Lightweight markdown-ish render: fence ```code``` as <pre>, keep other text as
    paragraphs with line breaks preserved. Good enough for instruction.md."""
    if not text:
        return '<div class="empty">— none —</div>'
    parts, buf, in_code = [], [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if in_code:
                parts.append(f'<pre class="code">{esc(chr(10).join(buf))}</pre>'); buf = []
            else:
                if buf:
                    parts.append(f'<div class="md-p">{esc(chr(10).join(buf))}</div>'); buf = []
            in_code = not in_code
            continue
        buf.append(line)
    if buf:
        parts.append((f'<pre class="code">{esc(chr(10).join(buf))}</pre>' if in_code
                      else f'<div class="md-p">{esc(chr(10).join(buf))}</div>'))
    return "".join(parts)


def _stat(v, label, cls=""):
    return f'<div class="stat {cls}"><div class="s-v">{v}</div><div class="s-l">{label}</div></div>'


def render_stats(t):
    """Two visually distinct cost panels: DRIVER (persona/claude-code, has real tokens)
    vs SUT (Copilot, no tokens — premiumRequests + code changes instead)."""
    if t.get("trajectory_steps"):
        return render_user_enabled_stats(t)

    ph, tok, cu = t["phases"], t["tokens"], t["copilot_usage"]
    driver = (
        _stat(fmt_int(t['n_persona_turns']), "persona turns") +
        _stat(fmt_int(t['n_copilot_calls']), "copilot calls") +
        _stat(fmt_secs(t['total']), "wall time") +
        _stat(fmt_secs(ph.get('agent')), "agent exec") +
        _stat(fmt_int(tok['input']), "input tok") +
        _stat(fmt_int(tok['cached']), "cached tok") +
        _stat(fmt_int(tok['output']), "output tok")
    )
    apis = (cu["apiMs"] / 1000) if cu.get("apiMs") else None
    na = '<span class="na">n/a *</span>'
    sut = (
        _stat(fmt_int(t['n_copilot_calls']), "times invoked") +
        _stat(f"{cu['premiumRequests']:.2f}" if cu['premiumRequests'] else "—", "premium req") +
        _stat(f"+{cu['linesAdded']}", "lines added") +
        _stat(f"−{cu['linesRemoved']}", "lines removed") +
        _stat(fmt_int(len(cu['files'])), "files") +
        _stat(fmt_secs(apis), "api time") +
        _stat(na, "input tok") +
        _stat(na, "cached tok") +
        _stat(fmt_int(cu['outputTokens']) if cu.get('outputTokens') else na, "output tok")
    )
    return (
        '<div class="panels">'
        f'<div class="panel drv"><div class="p-h">🧑 Persona driver <span class="muted">claude-code · '
        f'{esc(t["models"]["persona"])}</span></div><div class="stats">{driver}</div></div>'
        f'<div class="panel sut"><div class="p-h">🤖 Copilot CLI <span class="muted">SUT (system under test) · '
        f'{esc(t["models"]["copilot"])}</span></div><div class="stats">{sut}</div>'
        f'<div class="p-note">* Copilot CLI writes only OUTPUT tokens to its local stream. input/cached tokens exist in the CAPI response but require a proxy to capture — not wired here.</div></div>'
        '</div>'
    )


def _model_set(calls):
    vals = sorted({str(c.get("chosen_model")) for c in calls if c.get("chosen_model")})
    return ", ".join(vals) if vals else "—"


def render_user_enabled_stats(t):
    calls = t.get("copilot_model_calls") or []
    user_calls = [c for c in calls if c.get("role") == "user_simulator"]
    code_calls = [c for c in calls if c.get("role") == "code_agent"]
    extra = t.get("trajectory_extra") or {}
    evaluation = t.get("interaction_evaluation") or {}
    stop = extra.get("stop_reason") or "—"
    outcome = extra.get("stop_outcome") or "—"
    eligible = evaluation.get("evaluation_eligible")
    eligible_display = "—" if eligible is None else ("yes" if eligible else "no")
    experience = evaluation.get("trajectory_experience_score")
    diagnostic_experience = evaluation.get("diagnostic_trajectory_experience_score")
    experience_display = (
        f"{experience:.3f}"
        if isinstance(experience, (int, float))
        else (
            f"diag {diagnostic_experience:.3f}"
            if isinstance(diagnostic_experience, (int, float))
            else "—"
        )
    )
    acceptance = evaluation.get("terminal_acceptance_score")
    diagnostic_acceptance = evaluation.get("diagnostic_terminal_acceptance") or {}
    acceptance_display = (
        str(acceptance)
        if acceptance is not None
        else (
            f"diag {diagnostic_acceptance.get('score')}"
            if diagnostic_acceptance.get("score") is not None
            else "—"
        )
    )
    perceived_task_success = evaluation.get("user_perceived_task_success_score")
    diagnostic_task_success = evaluation.get(
        "diagnostic_user_perceived_task_success_score"
    )
    perceived_task_success_display = (
        f"{perceived_task_success}/5"
        if perceived_task_success is not None
        else (
            f"diag {diagnostic_task_success}/5"
            if diagnostic_task_success is not None
            else "—"
        )
    )
    overall_satisfaction = evaluation.get("overall_satisfaction_score")
    diagnostic_satisfaction = evaluation.get("diagnostic_overall_satisfaction") or {}
    overall_satisfaction_display = (
        f"{overall_satisfaction}/5"
        if overall_satisfaction is not None
        else (
            f"diag {diagnostic_satisfaction.get('score')}"
            if diagnostic_satisfaction.get("score") is not None
            else "—"
        )
    )
    atomic_self = evaluation.get("atomic_criteria_score_self")
    preference_self = evaluation.get("persona_preference_score_self")
    independent_satisfaction = evaluation.get(
        "independent_predicted_satisfaction_score"
    )
    independent_task_success = evaluation.get(
        "independent_predicted_task_success_score"
    )
    user_panel = (
        _stat(fmt_int(len(user_calls)), "simulator calls") +
        _stat(fmt_int(t["n_persona_turns"]), "user steps") +
        _stat(esc(_model_set(user_calls)), "chosen models") +
        _stat(fmt_secs(t["total"]), "wall time")
    )
    code_panel = (
        _stat(fmt_int(len(code_calls)), "code-agent calls") +
        _stat(fmt_int(t["n_copilot_sessions"]), "code turns") +
        _stat(esc(_model_set(code_calls)), "chosen models") +
        _stat(esc(stop), "stop reason") +
        _stat(esc(outcome), "stop outcome") +
        _stat(fmt_int(extra.get("grace_turns_used")), "grace turns") +
        _stat(eligible_display, "eval eligible") +
        _stat(experience_display, "experience") +
        _stat(esc(atomic_self) if atomic_self is not None else "—", "atomic pass rate") +
        _stat(
            f"{preference_self}/5" if preference_self is not None else "—",
            "persona preference",
        ) +
        _stat(perceived_task_success_display, "perceived task success") +
        _stat(overall_satisfaction_display, "self satisfaction") +
        _stat(
            f"{independent_task_success}/5"
            if independent_task_success is not None
            else "—",
            "independent task success",
        ) +
        _stat(
            f"{independent_satisfaction}/5"
            if independent_satisfaction is not None
            else "—",
            "independent satisfaction",
        ) +
        _stat(acceptance_display, "acceptance")
    )
    rows = []
    for c in calls:
        role = "simulated user" if c.get("role") == "user_simulator" else "code agent"
        rows.append(
            f'<tr><td>{esc(role)}</td><td>{esc(c.get("label") or "")}</td><td>{esc(c.get("turn"))}</td>'
            f'<td><code>{esc(c.get("requested_model"))}</code></td>'
            f'<td><code>{esc(c.get("chosen_model"))}</code></td></tr>'
        )
    table = (
        '<div class="df-h">Auto-routing model calls</div>'
        '<table class="model-tbl"><tr><th>role</th><th>phase</th><th>turn</th><th>requested</th><th>chosen</th></tr>'
        + "".join(rows)
        + '</table>'
    ) if rows else ""
    truncation = extra.get("truncation") or {}
    pending = ""
    if truncation:
        pending = (
            '<div class="p-note"><strong>Turn-budget truncation:</strong> '
            f'{esc(truncation.get("reason") or "turn budget exhausted")}; '
            f'pending action <code>{esc(truncation.get("pending_action") or "—")}</code>, '
            f'type <code>{esc(truncation.get("pending_message_type") or "—")}</code>. '
            f'<strong>Pending message:</strong> '
            f'{esc(truncation.get("pending_message") or "(none)")}. '
            f'<strong>Reason:</strong> '
            f'{esc(truncation.get("pending_reason") or "(none)")}. '
            f'<strong>Aggregate evaluation:</strong> excluded'
            f'{": " + esc(evaluation.get("evaluation_exclusion_reason")) if evaluation.get("evaluation_exclusion_reason") else ""}.'
            '</div>'
        )
    return (
        '<div class="panels">'
        f'<div class="panel drv"><div class="p-h">🧑 Simulated user <span class="muted">Copilot CLI auto</span></div><div class="stats">{user_panel}</div></div>'
        f'<div class="panel sut"><div class="p-h">🤖 Code agent <span class="muted">Copilot CLI auto · same task session</span></div><div class="stats">{code_panel}</div></div>'
        '</div>' + pending + table
    )


def render_env(t):
    """The Dockerfile is what matters; show only meaningful config keys (skip the
    harbor defaults like force_build/delete/override_* that are empty/noise)."""
    env = t["environment"]
    KEEP = {"type", "image", "import_path"}
    rows = "".join(
        f'<tr><td class="e-k">{esc(k)}</td><td class="e-v">{esc(v)}</td></tr>'
        for k, v in env.items()
        if k in KEEP and v not in (None, "", False) and not isinstance(v, (dict, list))
    ) if isinstance(env, dict) else ""
    env_tbl = f'<table class="env-tbl">{rows}</table>' if rows else ""
    df = (f'<div class="df-h">Dockerfile</div><pre class="code dockerfile">{esc(t["dockerfile"])}</pre>'
          if t.get("dockerfile") else '')
    return (env_tbl + df) or '<div class="empty">— no environment info captured —</div>'


def render_conversation(t):
    """Chat-style, one-question-one-answer. Each persona turn is a left bubble; when it
    calls Copilot, the matching copilot session is shown as nested right bubbles. Text-mode
    copilot (no structured session) falls back to the raw shell output."""
    if t.get("trajectory_steps"):
        return render_trajectory_conversation(t)

    sessions = list(t["copilot_sessions"])
    si = 0
    out = []
    for tn in t["persona_turns"]:
        out.append(render_persona_bubble(tn))
        # for each copilot call in this turn, emit the matching session (or text fallback)
        for tl in tn["tools"]:
            if not tl.get("is_copilot_call"):
                continue
            if si < len(sessions):
                out.append(render_copilot_bubble(sessions[si]["rows"], si))
                si += 1
            else:
                # text-mode: copilot ran without --output-format json → no structured stream
                out.append(render_copilot_textmode(tl))
    body = "".join(x for x in out if x) or '<div class="empty">— no transcript —</div>'
    return f'<div class="chat">{body}</div>'


def render_trajectory_conversation(t):
    out = []
    for step in t.get("trajectory_steps") or []:
        extra = step.get("extra") or {}
        source = step.get("source")
        is_user = source == "user"
        role = "simulated user" if is_user else "code agent"
        model = extra.get("chosen_model") or step.get("model_name") or ""
        phase = extra.get("phase") or extra.get("turn") or ""
        message_type = extra.get("message_type") or ""
        meta = []
        if phase != "":
            meta.append(f"phase/turn: {phase}")
        if message_type:
            meta.append(f"message_type: {message_type}")
        if model:
            meta.append(f"model: {model}")
        msg = step.get("message") or ""
        obs = ""
        observation = step.get("observation") or {}
        for result in observation.get("results") or []:
            if isinstance(result, dict) and result.get("content"):
                obs += str(result.get("content")) + "\n"
        obs_html = (
            f'<details class="obs"><summary>user-visible activity + git diff</summary><pre class="code">{esc(trunc(obs, 6000))}</pre></details>'
            if obs.strip() else ""
        )
        body = (
            f'<div class="msg-meta">{esc(" · ".join(meta))}</div>'
            f'<div class="msg-text">{esc(trunc(msg, 3500))}</div>'
            f'{obs_html}'
        )
        if is_user:
            out.append(
                '<div class="bubble-row right">'
                f'<div class="bub-wrap"><div class="b-name">🗣️ {role}</div><div class="bubble drv-b">{body}</div></div>'
                '<div class="avatar av-drv">🧑</div></div>'
            )
        else:
            out.append(
                '<div class="bubble-row left"><div class="avatar av-sut">🤖</div>'
                f'<div class="bub-wrap"><div class="b-name">🤖 {role}</div><div class="bubble sut-b">{body}</div></div></div>'
            )
    body = "".join(out) or '<div class="empty">— no transcript —</div>'
    return f'<div class="chat">{body}</div>'


CSS = """
:root{--bg:#0d0f15;--panel:#161922;--panel2:#1d2130;--line:#2a3040;--txt:#e3e7f2;--muted:#8b93a7;--accent:#4a78c2;
--drv:#4a78c2;--sut:#3fb27f}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:28px 22px 90px}
h1{font-size:23px;margin:0 0 4px}
.lead{color:var(--muted);margin:0 0 24px;font-size:13px}
.lead code,.muted code{background:var(--panel2);padding:1px 6px;border-radius:5px;color:#bcd}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.muted{color:var(--muted)}
.na{color:#6b7286}
/* overview cards */
.summary{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 28px}
.scard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;min-width:170px;border-left:4px solid var(--sc,#4a78c2);transition:transform .08s,border-color .08s}
a.scard:hover{transform:translateY(-2px);border-color:var(--sc,#4a78c2)}
.scard .se{font-size:22px}.scard .sn{font-weight:600;margin:4px 0 2px;color:var(--txt)}
.scard .sm{color:var(--muted);font-size:12px}.scard .sr{margin-top:8px;font-size:13px;font-weight:600}
/* case shell */
.case{background:var(--panel);border:1px solid var(--line);border-top:3px solid var(--accent);border-radius:14px;padding:18px 20px;margin:0 0 26px}
.case-h{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}
.case-id{display:flex;align-items:center;gap:12px}
.emoji{font-size:30px}.blurb{font-weight:600;font-size:16px}
.taskname{color:var(--muted);font-size:12px;font-family:ui-monospace,monospace}
.badge{padding:5px 12px;border-radius:20px;font-weight:700;font-size:13px;white-space:nowrap}
.badge.pass{background:#15351f;color:#5ee08a;border:1px solid #2c6b3f}
.badge.fail{background:#3a1717;color:#ff8a8a;border:1px solid #6b2c2c}
.badge.partial{background:#352f15;color:#e0c95e;border:1px solid #6b5f2c}
.badge.gray{background:#23262f;color:#8b93a7}
/* collapsible sections */
.sec{border:1px solid var(--line);border-radius:11px;margin:0 0 12px;background:#12141c;overflow:hidden}
.sec[open]{background:#13161f}
.sec-h{cursor:pointer;padding:12px 15px;display:flex;align-items:center;gap:12px;list-style:none;user-select:none;font-weight:600}
.sec-h::-webkit-details-marker{display:none}
.sec-h::before{content:"▸";color:var(--muted);font-size:12px;transition:transform .12s}
.sec[open] .sec-h::before{transform:rotate(90deg)}
.sec-h:hover{background:#181b25}
.sec-t{font-size:14px}
.sec-sum{color:var(--muted);font-weight:400;font-size:12px;margin-left:auto;font-family:ui-monospace,monospace}
.sec-b{padding:4px 16px 16px;border-top:1px solid var(--line)}
/* task */
.chip{display:inline-block;background:var(--panel2);border:1px solid var(--line);border-radius:20px;padding:3px 11px;font-size:12px;margin:8px 6px 4px 0;color:#bcd}
.task-desc{margin:8px 0 12px;color:#cfd6e8}
.md-p{white-space:pre-wrap;word-break:break-word;margin:8px 0}
/* env */
.env-tbl{width:100%;border-collapse:collapse;font-size:13px;margin:6px 0 12px}
.env-tbl td{padding:5px 8px;border-top:1px solid var(--line)}
.e-k{color:var(--muted);width:160px}.e-v{font-family:ui-monospace,monospace}
.df-h{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);margin:10px 0 5px}
.model-tbl{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0 2px;background:#0f1219;border:1px solid var(--line)}
.model-tbl th,.model-tbl td{padding:6px 8px;border-top:1px solid var(--line);text-align:left}
.model-tbl th{color:var(--muted);font-weight:600;background:#121620}
/* persona */
.persona-card{display:flex;gap:14px;align-items:center;padding:8px 0}
.persona-card .emoji{font-size:34px}
pre.persona-sp{max-height:360px;background:#0e1118;border-color:#3a2c4c}
/* stats: driver vs SUT panels — clean rows, not a grid of boxes */
.panels{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:820px){.panels{grid-template-columns:1fr}}
.panel{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:#0f1219}
.panel.drv{box-shadow:inset 3px 0 0 var(--drv)}
.panel.sut{box-shadow:inset 3px 0 0 var(--sut)}
.p-h{font-weight:600;font-size:13px;margin-bottom:12px;display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.p-h .muted{font-size:11px;font-weight:400}
.p-note{font-size:11px;color:var(--muted);margin-top:11px;font-style:italic;border-top:1px solid var(--line);padding-top:8px}
.stats{display:flex;flex-direction:column;gap:0}
.stat{display:flex;align-items:baseline;justify-content:space-between;gap:14px;padding:7px 2px;border-top:1px solid rgba(255,255,255,.05)}
.stat:first-child{border-top:0}
.s-v{font-size:16px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:.2px}
.s-l{font-size:12px;color:var(--muted);order:-1}
.panel.drv .s-v{color:#bcd4f5}
.panel.sut .s-v{color:#b6ecd0}
/* chat */
/* WeChat-style chat: persona = me (right, green), copilot = them (left, grey) */
.chat{display:flex;flex-direction:column;gap:14px;padding:14px;background:#0a0c10;border:1px solid var(--line);border-radius:12px}
.msg-meta{font-size:11px;color:var(--muted);margin-bottom:5px;font-family:ui-monospace,monospace}
.obs{margin-top:10px;border-top:1px solid rgba(255,255,255,.08);padding-top:8px}
.obs summary{cursor:pointer;color:var(--muted);font-size:12px}
.bubble-row{display:flex;align-items:flex-start;gap:9px;max-width:100%}
.bubble-row.left{justify-content:flex-start}
.bubble-row.right{justify-content:flex-end}
.avatar{flex:0 0 34px;width:34px;height:34px;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:18px;border:1px solid var(--line)}
.av-drv{background:#163a2a}
.av-sut{background:#1a2740}
.av-sys{background:#23262f}
.bub-wrap{display:flex;flex-direction:column;max-width:76%;min-width:0}
.bubble-row.right .bub-wrap{align-items:flex-end}
.b-name{font-size:11px;color:var(--muted);margin:0 4px 3px}
.bubble{position:relative;border-radius:10px;padding:9px 12px;word-break:break-word}
/* speech-bubble tails */
.sys-b{background:#15171e;color:#9aa3b8;border:1px solid var(--line)}
.sys-b::after{content:"";position:absolute;top:11px;left:-6px;border:6px solid transparent;border-right-color:#15171e}
.drv-b{background:#1f6f3f;color:#eafff2;border:1px solid #2c8a52}
.drv-b::after{content:"";position:absolute;top:11px;right:-6px;border:6px solid transparent;border-left-color:#1f6f3f}
.sut-b{background:#1c222e;color:var(--txt);border:1px solid #2c3340}
.sut-b::after{content:"";position:absolute;top:11px;left:-6px;border:6px solid transparent;border-right-color:#1c222e}
.sut-b.textmode{border-style:dashed}
.drv-b .copilot-call,.drv-b .bash{background:#18482f;border-color:#2c8a52}
.drv-b pre.code{background:#143524;border-color:#2c8a52;color:#d6ffe6}
.b-head{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin-bottom:7px;font-weight:600}
.msg-text{white-space:pre-wrap;word-break:break-word}
.msg-text.dim{color:var(--muted);font-style:italic}
.copilot-call{margin-top:8px;background:#0d1f17;border:1px solid #2c6b4f;border-radius:8px;padding:8px}
.cc-tag{display:inline-block;font-size:11px;font-weight:700;color:#5ee0a0;margin-bottom:4px}
.bash{margin-top:8px;background:#1a1d26;border:1px solid var(--line);border-radius:8px;padding:8px}
.b-tag{display:inline-block;font-size:11px;color:var(--muted);margin-bottom:4px}
.tm-note{font-size:12px;color:var(--muted);margin-top:8px;font-style:italic}
.cp-row{margin:9px 0 0;border-left:3px solid var(--line);padding:2px 0 2px 11px}
.cp-tag{display:inline-block;font-size:11px;font-weight:600;margin-bottom:3px;color:#9fb0d0}
.cp-instr{border-left-color:#5ee0a0}.cp-reason{border-left-color:#5a5f72}
.cp-msg{border-left-color:#4a78c2}.cp-tool{border-left-color:#c79a4a}
.cp-toolres{border-left-color:#7a8294}.cp-result{border-left-color:#5ee08a}
/* code + diff */
pre.code{margin:5px 0 0;white-space:pre-wrap;word-break:break-word;font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;color:#cdd6e8;background:#0c0e14;border:1px solid var(--line);border-radius:7px;padding:9px 11px;overflow:auto}
pre.dockerfile{max-height:340px}
pre.diff .d-add{color:#5ee08a;display:block}
pre.diff .d-del{color:#ff8a8a;display:block}
pre.diff .d-ctx{color:#9aa3b8;display:block}
/* questionnaire */
.qbox{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:4px 0}
.q-h{font-size:13px;font-weight:600;margin-bottom:10px}.q-h .muted{font-weight:400}
.q-mean{float:right;color:#9fd0a0;font-family:ui-monospace,monospace;font-size:12px}
.q-empty{color:var(--muted);font-size:12px;padding:6px 0}
.qt{width:100%;border-collapse:collapse;font-size:13px}
.qt td{padding:6px 8px;vertical-align:middle;border-top:1px solid var(--line)}
.qt tr:first-child td{border-top:none}
.q-dim{font-weight:600;white-space:nowrap;width:140px}
.q-bar-c{position:relative;width:120px;background:#11141c;border-radius:5px;height:18px;padding:0}
.q-bar{height:18px;border-radius:5px}
.q-bar.q-hi{background:#3a9a55}.q-bar.q-mid{background:#b8902f}.q-bar.q-lo{background:#b3493f}
.q-sc{position:absolute;right:6px;top:0;line-height:18px;font-size:11px;font-family:ui-monospace,monospace;color:#dfe3ee}
.q-reason{color:var(--muted);font-size:12px}
.empty{color:var(--muted);font-style:italic;padding:14px;text-align:center}
"""


def _shell(job: Path, title: str, lead: str, body: str) -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><style>{CSS}</style></head>
<body><div class="wrap">
  <h1>🎭 Persona drives the Copilot CLI</h1>
  <p class="lead">{lead}</p>
  {body}
</div></body></html>"""


def render_page(job: Path, trials):
    """The job overview page: summary cards (each links to its per-case html) + every case inline."""
    cards = []
    for t in trials:
        emoji, blurb, color = persona_style(t["name"])
        turn_count = len(t.get("trajectory_steps") or []) or t["n_persona_turns"]
        inner = (
            f'<div class="se">{emoji}</div>'
            f'<div class="sn">{esc(blurb)}</div>'
            f'<div class="sm">{fmt_int(t["n_copilot_calls"])} copilot calls · {fmt_int(turn_count)} turns · {fmt_secs(t["total"])}</div>'
            f'<div class="sr">{reward_badge(t["reward"])}</div>'
        )
        href = t.get("href")
        if href:
            cards.append(f'<a class="scard" href="{esc(href)}" style="--sc:{color};text-decoration:none">{inner}</a>')
        else:
            cards.append(f'<div class="scard" style="--sc:{color}">{inner}</div>')
    lead = ('Each card is one Harbor trial with a simulated user persona and a real GitHub Copilot CLI code agent. '
            'New user-enabled runs show the wrapper trajectory plus every auto-routed chosen model; legacy runs show the '
            f'persona driver and nested Copilot session. Click a card for its standalone page. Job: <code>{esc(job.name)}</code>')
    body = f'<div class="summary">{"".join(cards)}</div>{"".join(render_trial(t) for t in trials)}'
    return _shell(job, f"Persona ↔ Copilot CLI — {job.name}", lead, body)


def render_single(job: Path, t) -> str:
    """One self-contained page for a single case."""
    lead = (f'Standalone view of case <code>{esc(t["name"])}</code> from job <code>{esc(job.name)}</code>. '
            'Shows the simulated-user/code-agent trajectory, satisfaction questionnaire, and per-call Copilot model routing when available.')
    return _shell(job, f"{t['name']} — {job.name}", lead, render_trial(t))


def latest_job() -> Path:
    jobs = sorted(JOBS_DIR.glob("persona-*"), key=lambda p: p.name)
    if not jobs:
        raise SystemExit(f"no jobs found under {JOBS_DIR}")
    return jobs[-1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", nargs="?", help="job dir under data/jobs (default: newest)")
    ap.add_argument("-o", "--out", help="output html path (default: <job>/case-viz.html)")
    args = ap.parse_args()

    job = Path(args.job) if args.job else latest_job()
    if not job.exists():
        raise SystemExit(f"job dir not found: {job}")
    trials = [p for p in job.iterdir() if p.is_dir() and (p / "result.json").exists()]
    if not trials:
        raise SystemExit(f"no trials with result.json under {job}")
    parsed = [parse_trial(p) for p in sorted(trials, key=lambda p: p.name)]
    out = Path(args.out) if args.out else job / "case-viz.html"

    # One standalone html per case, written into the case's own trial subdir. The
    # overview page links to each via a relative path (href) so file:// links work.
    per_case = []
    for t in parsed:
        case_html = t["dir"] / f"{t['dir'].name}.html"
        case_html.write_text(render_single(job, t))
        t["href"] = os.path.relpath(case_html, out.parent)   # relative to the overview page
        per_case.append(case_html)

    out.write_text(render_page(job, parsed))
    print(f"job:    {job}")
    for t in parsed:
        turn_count = len(t.get("trajectory_steps") or []) or t["n_persona_turns"]
        print(f"  {t['name']:44} reward={t['reward']}  copilot_calls={t['n_copilot_calls']}  turns={turn_count}")
        case_html = t["dir"] / f"{t['dir'].name}.html"
        print(f"      case html: file://{case_html.resolve()}")
    print(f"\noverview: {out}")
    print(f"open:     file://{out.resolve()}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build_schema.py — a static reference page for the persona SCHEMA itself.

Where build_personas.py shows the *distribution* of a concrete persona database,
this page documents the *schema*: every attribute a persona can have, the candidate
values it ranges over, the interaction stage it influences (scope), and a one-line
description of what it does. It's the index-page port of viewer.html's "Schema
Overview" tab, kept in sync with src/personas/schema.py and persona.py so the
attribute list matches Persona.to_system_prompt() exactly.

Self-contained (no server, no assets, no JS). Emits one HTML sub-page that
build_index.py inlines under the 🧬 Schema tab.

Usage:
    python3 src/viz/build_schema.py            # -> data/viz/schema.html
    python3 src/viz/build_schema.py --out path.html
"""
from __future__ import annotations

import argparse
import html
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "data" / "viz" / "schema.html"


# ── schema definition (ported from persona/viewer.html, kept in sync with
#    src/personas/schema.py + persona.py) ────────────────────────────────────
# each attr: (description, scope-or-None, [candidate values])
PREFERENCE = {
    "trait": ("Social-interaction style; affects message length, chit-chat, and how directly the user engages the agent.", None, ["extroverted", "introverted"]),
    "emotion": ("Current affective state; modulates tone of feedback and tolerance for friction.", None, ["calm", "sad", "angry", "anxious", "excited"]),
    "openness": ("Willingness to consider novel or experimental approaches suggested by the agent vs. preferring conventional, well-trodden solutions.", None, ["open", "conventional"]),
    "conscientiousness": ("Degree of organization and attention to detail; high users track edge cases, naming, and cleanliness, low users are easygoing about thoroughness.", None, ["organized", "easygoing"]),
    "agreeableness": ("Cooperative vs. confrontational stance when the user disagrees with the agent; affects bluntness of feedback and willingness to push back.", None, ["agreeable", "critical"]),
}

CODING_CONCRETE = {
    "prompt_verbosity": ("Whether a user prefers to use a more verbose prompt to run the agent.", "Initial Prompt", ["concise", "verbose"]),
    "prompt_structure": ("Whether a user prefers to list the task in a structured guideline (step 1, step 2...) or unstructured natural language.", "Initial Prompt", ["natural-language", "structured"]),
    "misleading_prior": ("Whether a user prefers to add its (possibly incorrect) knowledge of the repo to the prompt.", "Initial Prompt", ["yes", "no"]),
    "preferred_coding_language": ("The preferred program language to solve the problem (if no language is specified).", "all", ["python", "java", "cpp", "javascript", "typescript", "go", "rust"]),
    "trust_in_agent": ("The user's prior trust in the coding agent's competence. High-trust users may grant autonomy and accept larger inferred changes; low-trust users may demand explanations, smaller steps, or explicit justification.", "interaction, review feedback, approval process", ["high", "low"]),
    "time_sensitivity": ("How urgently the user needs a working result. High-sensitivity users favor fast, working fixes and may accept tech debt or skipped exploration; low-sensitivity users tolerate longer, more thorough work.", "interaction, approval process", ["high", "low"]),
    "context_provision": ("How much surrounding context (relevant files, error logs, links) the user supplies up front vs. expecting the agent to discover it.", "Initial Prompt, interaction", ["minimal", "rich"]),
    "specification_completeness": ("How completely the requirements are stated. Underspecified users leave acceptance criteria, edge cases, or constraints implicit.", "Initial Prompt", ["complete", "underspecified"]),
    "clarification_responsiveness": ("How readily and fully the user answers the agent's clarifying questions during the task.", "interaction", ["responsive", "reluctant"]),
    "review_granularity": ("How closely the user inspects produced changes: line-by-line diff review vs. a high-level summary.", "review feedback", ["line-by-line", "high-level"]),
    "explanation_demand": ("Whether the user wants the agent to justify its reasoning and decisions, or only cares about the final outcome.", "interaction, review feedback", ["wants-explanation", "outcome-only"]),
    "testing_preference": ("Whether the user expects tests to be written and/or run as part of the change.", "interaction, approval process", ["require-tests", "skip-tests"]),
    "documentation_preference": ("How much inline documentation (comments, docstrings, README updates) the user expects.", "interaction, review feedback", ["required", "minimal"]),
    "code_style_strictness": ("How much the user cares about style conventions, linting, and formatting consistency.", "review feedback, approval process", ["strict", "lenient"]),
    "error_tolerance": ("How the user reacts when the agent produces a bug or mistake: forgiving and iterative vs. critical and low-patience.", "review feedback, interaction", ["forgiving", "critical"]),
    "scope_stability": ("Tendency to keep the task fixed vs. introducing new requirements or scope creep mid-interaction.", "interaction", ["focused", "expanding"]),
    "tool_permission": ("Willingness to let the agent execute commands, install packages, or modify the environment.", "approval process, interaction", ["permissive", "restrictive"]),
    "dependency_preference": ("Attitude toward adding third-party dependencies vs. solving with existing/standard-library code.", "review feedback, approval process", ["minimal-deps", "open-to-deps"]),
    "performance_sensitivity": ("How much the user weighs runtime/efficiency concerns in evaluating a solution.", "review feedback", ["high", "low"]),
    "feedback_specificity": ("How precise the user's feedback is when requesting changes: pinpointed and actionable vs. vague and impressionistic.", "review feedback", ["specific", "vague"]),
}

CODING_ABSTRACT = {
    "coding_expertise": ("General programming skill. High-expertise users can read and critique complex diffs and give precise technical feedback; low-expertise users rely on the agent and struggle to judge correctness.", "all", ["high", "low"]),
    "repo_expertise": ("Familiarity with the targeted project. High-expertise users know the architecture, conventions, and where things live; low-expertise users are unfamiliar and may give incorrect pointers (interacts with misleading_prior).", "all", ["high", "low"]),
    "python_expertise": ("The expertise level of the user in the Python programming language. Affects ability to evaluate Python code and the quality of feedback on it.", "all", ["high", "low"]),
    "java_expertise": ("The expertise level of the user in the Java programming language. Affects ability to evaluate Java code and the quality of feedback on it.", "all", ["high", "low"]),
    "cpp_expertise": ("The expertise level of the user in the C++ programming language. Affects ability to evaluate C++ code and the quality of feedback on it.", "all", ["high", "low"]),
    "javascript_expertise": ("The expertise level of the user in the JavaScript programming language. Affects ability to evaluate JavaScript code and the quality of feedback on it.", "all", ["high", "low"]),
    "typescript_expertise": ("The expertise level of the user in the TypeScript programming language. Affects ability to evaluate TypeScript code and the quality of feedback on it.", "all", ["high", "low"]),
}

SCENARIO = {
    "terminal": {
        "command_confirmation": ("Whether each shell command must be explicitly approved before execution or the agent may auto-run.", "approval process", ["confirm-each", "auto-run"]),
        "terminal_output_verbosity": ("Desired amount of streamed logs and intermediate output in the terminal.", "interaction", ["verbose", "quiet"]),
        "destructive_command_caution": ("Sensitivity to risky or irreversible commands (e.g., rm -rf, force push, schema migrations).", "approval process", ["cautious", "relaxed"]),
    },
    "vscode": {
        "edit_application_mode": ("How the user applies the agent's proposed edits: reviewing each change in the diff view and accepting/discarding hunks individually vs. letting the agent apply edits directly to the file.", "review feedback, approval process", ["review-diffs", "auto-apply"]),
        "context_attachment": ("Whether the user explicitly attaches context to the chat (e.g., #file, #selection, @workspace references) or relies on the agent automatically using the currently open/focused file.", "Initial Prompt, interaction", ["explicit", "implicit"]),
        "chat_mode_preference": ("Preferred chat surface for issuing requests: inline chat anchored at the cursor in the editor vs. the side-panel chat conversation.", "interaction", ["inline", "side-panel"]),
    },
}

BASIC_INFO_DESC = {
    "id": "Unique persona identifier.",
    "name": "Display name (identity only, does not affect coding behaviour).",
    "age": "Age in years, sampled from 19-65.",
    "sex": "One of female / male / non-binary.",
    "education": "Educational background (high school ... PhD / self-taught).",
    "occupation": "Role, e.g. student, senior software engineer, data scientist, etc.",
    "region": "Geographical region the user is based in, e.g. United States.",
}


CSS = """
.wrap{max-width:1100px;margin:0 auto;padding:26px 20px 80px}
h1{font-size:22px;margin:0 0 4px}
.sub{color:var(--mut);font-size:13px;margin:0 0 20px}
.sub code{background:#161b22;padding:1px 6px;border-radius:5px}
.card{background:#161b22;border:1px solid #30363d;border-radius:14px;padding:18px 20px;margin-bottom:18px}
.card h2{margin:0 0 4px;font-size:16px}
.card h2 .count{color:var(--mut);font-weight:400;font-size:13px;margin-left:8px}
.card .lead{color:var(--mut);margin:0 0 14px;font-size:13px}
.flow{display:flex;gap:10px;flex-wrap:wrap;align-items:stretch;margin-bottom:6px}
.flow .node{flex:1;min-width:170px;background:#0d1117;border:1px solid #30363d;border-radius:12px;padding:12px}
.flow .node b{display:block;color:var(--ac);margin-bottom:4px}
.flow .node small{color:var(--mut)}
.attr{border-top:1px solid #30363d;padding:12px 0}
.attr:first-of-type{border-top:none}
.attr-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.attr-name{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;color:#3fb950;font-weight:600}
.scope{font-size:11px;color:#d29922;border:1px solid #50421f;background:#2a230f;padding:1px 8px;border-radius:999px}
.vals{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
.val-chip{font-size:11px;background:#1f2937;border:1px solid #30363d;padding:1px 8px;border-radius:999px;color:var(--fg)}
.attr-desc{color:var(--mut);margin-top:6px;font-size:13px}
"""


def esc(s) -> str:
    return html.escape(str(s)) if s is not None else ""


def attr_row(name: str, spec: tuple) -> str:
    desc, scope, vals = spec
    scope_html = f'<span class="scope">scope: {esc(scope)}</span>' if scope else ""
    vals_html = "".join(f'<span class="val-chip">{esc(v)}</span>' for v in vals)
    return (f'<div class="attr"><div class="attr-head">'
            f'<span class="attr-name">{esc(name)}</span>{scope_html}'
            f'<span class="vals">{vals_html}</span></div>'
            f'<div class="attr-desc">{esc(desc)}</div></div>')


def group_card(title: str, count: int, lead: str, group: dict) -> str:
    rows = "".join(attr_row(n, s) for n, s in group.items())
    return (f'<div class="card"><h2>{esc(title)}<span class="count">{count} attributes</span></h2>'
            f'<p class="lead">{esc(lead)}</p>{rows}</div>')


def render(out: Path) -> None:
    intro = (
        '<div class="card">'
        '<h2>Persona schema overview</h2>'
        '<p class="lead">Each simulated user is a fully-instantiated point in a multi-level attribute space '
        '(see <code>persona/schema/persona_schema_v1.md</code>). A persona is rendered into the user simulator\'s '
        'system prompt via <code>Persona.to_system_prompt(scenario=...)</code> — selecting a scenario appends '
        'only that scenario\'s block.</p>'
        '<div class="flow">'
        '<div class="node"><b>basic_information</b><small>identity only — id, name, age, sex, education, occupation, region. Does not drive behaviour.</small></div>'
        '<div class="node"><b>preference</b><small>5 Big-Five (OCEAN) personality-aware traits.</small></div>'
        '<div class="node"><b>coding_specific</b><small>20 concrete coding attributes + 7 abstract expertise attributes.</small></div>'
        '<div class="node"><b>scenario_specific</b><small>terminal (CLI agents) &amp; vscode (chat session) blocks.</small></div>'
        '</div></div>'
    )

    basic_rows = "".join(
        f'<div class="attr"><div class="attr-head"><span class="attr-name">{esc(n)}</span></div>'
        f'<div class="attr-desc">{esc(d)}</div></div>'
        for n, d in BASIC_INFO_DESC.items())
    basic_card = (
        '<div class="card"><h2>basic_information<span class="count">7 fields</span></h2>'
        '<p class="lead">Identity-only fields, sampled from candidate pools; they do not affect coding '
        'behaviour and are not listed in the system prompt body (name/age/occupation appear only in the '
        f'opening line).</p>{basic_rows}</div>'
    )

    body = (
        '<div class="wrap">'
        '<h1>🧬 Persona schema</h1>'
        '<p class="sub">The full attribute schema every persona is sampled from — names, candidate values, '
        'the interaction stage each one influences (<b>scope</b>), and what it does. Kept in sync with '
        '<code>src/personas/schema.py</code> and <code>persona.py</code>.</p>'
        + intro
        + basic_card
        + group_card("preference — Personality (Big-Five)", 5,
                     "Spans the OCEAN traits; modulates tone, message length, and how the user pushes back.", PREFERENCE)
        + group_card("coding_specific.concrete — Coding preferences", 20,
                     "Concrete, observable coding-interaction preferences. Scopes map to the interaction stage each attribute influences.", CODING_CONCRETE)
        + group_card("coding_specific.abstract — Expertise", 7,
                     "Latent skill levels that shape how well the user can judge and critique the agent's work.", CODING_ABSTRACT)
        + group_card("scenario_specific.terminal", 3,
                     "Preferences specific to terminal/CLI coding agents (e.g., Claude Code, Copilot CLI).", SCENARIO["terminal"])
        + group_card("scenario_specific.vscode", 3,
                     "Preferences specific to the VS Code chat session (e.g., GitHub Copilot Chat) editing the open file.", SCENARIO["vscode"])
        + '</div>'
    )

    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Persona schema</title><style>' + CSS + '</style></head><body>'
        + body + '</body></html>'
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    kb = out.stat().st_size // 1024
    print(f"[schema] persona-schema reference page ({kb:,} KB) -> {out}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    render(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

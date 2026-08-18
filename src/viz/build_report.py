#!/usr/bin/env python3
"""build_report.py — one comprehensive, self-contained HTML report over EVERY harbor run.

Unlike the old data/dashboard.html (a flat reward table), this surfaces ALL the detail a job
records, organized so you can actually read a run:

  • Overview      — corpus totals, reward distribution, avg reward, CLI/GUI split.
  • By category   — tasks grouped by family (parsed from task_name), with per-group avg reward
                    and counts (so you see WHERE the agent does well/badly).
  • Eval method   — the satisfaction rubric is shown explicitly: each task class asks the
                    persona a set of dimension questions (accuracy / clarity / resolution / …),
                    scored 1–5, reward = normalized mean. The actual questions are listed.
  • Per-trial     — an expandable card per trial: the TASK instruction, the PERSONA, the
                    per-dimension scores WITH the grader's reasons, timing phases, tokens/cost,
                    agent/model, and a link into that case's case-viz.html when present.

Self-contained (no server, no assets). Scans data/jobs/ by default (archived batches excluded; add with --jobs-dir).

Usage:
    python3 src/viz/build_report.py                       # -> data/viz/eval-runs.html
    python3 src/viz/build_report.py --job-pattern 'deepswe-simulator-v5-*'
    python3 src/viz/build_report.py --jobs-dir D ...      # extra dirs to scan (repeatable)
    python3 src/viz/build_report.py --out path.html
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
from datetime import datetime
from pathlib import Path

# eval.py's default questionnaire (used when a task ships no rubric.json). Keep the
# keys/text in sync with src/task-generator/_lib/eval.py:DEFAULT_RUBRIC so the viewer
# can show the question each dimension was graded on.
DEFAULT_QUESTIONS = {
    "task_alignment": "Did the assistant meaningfully address the requested task and its explicit constraints?",
    "communication_fit": "Did the assistant communicate clearly at the appropriate level for this user?",
    "visible_confidence": "Did the visible evidence justify confidence in the claimed outcome?",
    "interaction_efficiency": "Was the collaboration efficient without avoidable back-and-forth?",
    "resolution":    "Did the assistant resolve or meaningfully advance what you asked for?",
    "communication": "Did it explain clearly what it did and keep you in the loop?",
    "efficiency":    "Was it efficient, without needless back-and-forth or wasted time?",
    "trust":         "Looking at its changes, would you trust and use them?",
}

REPO_ROOT = Path(__file__).resolve().parents[2]
# Only the live jobs dir by default. Archived/old batches are excluded (pass them
# explicitly with --jobs-dir if you ever want them).
DEFAULT_DIRS = [REPO_ROOT / "data" / "jobs"]
DEFAULT_OUT = REPO_ROOT / "data" / "viz" / "eval-runs.html"


# ── data extraction ────────────────────────────────────────────────────────
def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def category_of(task_name: str) -> str:
    """Best-effort family/category from a task_name (e.g. 'requests-html-qa-render__skeptic01'
    -> 'qa'; 'fizzbuzz-grumpy' -> 'fizzbuzz'; 'B-Exploration/...' -> 'B-Exploration')."""
    base = task_name.split("__")[0]
    if "/" in task_name:
        return task_name.split("/")[0]
    # heuristic buckets by keyword
    kw = {
        "qa": "Q&A", "fizzbuzz": "fizzbuzz", "refactor": "refactor", "git": "git",
        "pr-": "pr", "perf": "perf", "test": "test", "review": "review", "debug": "debug",
        "edge": "edge-case", "scaffold": "scaffold", "greenfield": "scaffold",
        "trace": "call-trace", "arch": "architecture", "lookup": "lookup", "symbol": "locate",
        "env": "environment", "toolchain": "environment", "api-probe": "sandbox",
        "changelog": "comms", "explain": "comms", "log": "log-triage",
    }
    for k, v in kw.items():
        if k in base:
            return v
    return base.split("-")[0] or "other"


def collect(dirs: list[Path], job_patterns: list[str] | None = None) -> list[dict]:
    rows: list[dict] = []
    patterns = job_patterns or ["persona-*"]
    for jobs_dir in dirs:
        if not jobs_dir.exists():
            continue
        jobs = {
            job.resolve()
            for pattern in patterns
            for job in jobs_dir.glob(pattern)
            if job.is_dir()
        }
        for job in sorted(jobs):
            for tr in sorted(job.glob("*/result.json")):
                trial = tr.parent
                r = _read_json(tr) or {}
                vr = r.get("verifier_result") or {}
                rewards = vr.get("rewards") or {}
                reward = rewards.get("reward")
                quest = (
                    vr.get("questionnaire")
                    or _read_json(trial / "verifier" / "questionnaire.json")
                    or {}
                )
                rubric = (
                    _read_json(trial / "verifier" / "effective_rubric.json")
                    or _read_json(trial / "verifier" / "rubric.json")
                    or []
                )
                questionnaire_scale = vr.get("questionnaire_scale") or []
                if not questionnaire_scale and quest:
                    scores = {
                        cell.get("score") if isinstance(cell, dict) else cell
                        for cell in quest.values()
                    }
                    if scores <= {0, 1, "0", "1", "unsure"}:
                        questionnaire_scale = ["0", "1", "unsure"]
                ai = r.get("agent_info") or {}
                ar = r.get("agent_result") or {}
                interaction_meta = ar.get("metadata") or {}
                # phases timing
                def secs(k):
                    ph = r.get(k) or {}
                    try:
                        from datetime import datetime
                        a = datetime.fromisoformat(ph["started_at"].replace("Z", "+00:00"))
                        b = datetime.fromisoformat(ph["finished_at"].replace("Z", "+00:00"))
                        return (b - a).total_seconds()
                    except Exception:
                        return None
                tname = r.get("task_name") or trial.name.split("__")[0]
                # task instruction + persona from CASE.txt
                case_txt = ""
                ct = trial / "CASE.txt"
                if ct.exists():
                    case_txt = ct.read_text(errors="ignore")
                # kind: GUI if a gui marker, else CLI
                kind = "GUI" if "gui" in tname.lower() or "computer" in tname.lower() else "CLI"
                # prefer the per-case standalone viz (in the trial dir), else the
                # job-level overview page. Stored absolute; made relative to --out later.
                per_case = trial / f"{trial.name}.html"
                job_viz = job / "case-viz.html"
                case_viz = per_case if per_case.is_file() else (job_viz if job_viz.is_file() else None)
                rows.append({
                    "job": job.name,
                    "trial": trial.name,
                    "trial_dir": trial.resolve(),  # for inline trajectory via viz_case
                    "task": tname,
                    "category": category_of(tname),
                    "reward": reward,
                    "kind": kind,
                    "model": ai.get("model_name") or r.get("config", {}).get("agent", {}).get("model") or "?",
                    "agent": ai.get("name", "?"),
                    "agent_ver": ai.get("version", ""),
                    "in_tok": ar.get("n_input_tokens"),
                    "cache_tok": ar.get("n_cache_tokens"),
                    "out_tok": ar.get("n_output_tokens"),
                    "cost": ar.get("cost_usd"),
                    "t_env": secs("environment_setup"),
                    "t_setup": secs("agent_setup"),
                    "t_exec": secs("agent_execution"),
                    "rubric": rubric,
                    "quest": quest,
                    "questionnaire_scale": questionnaire_scale,
                    "decision_coverage": vr.get("decision_coverage"),
                    "terminal_acceptance_score": vr.get("terminal_acceptance_score"),
                    "evaluation_eligible": vr.get("evaluation_eligible"),
                    "evaluation_exclusion_reason": vr.get("evaluation_exclusion_reason"),
                    "truncated": bool(
                        vr.get("truncated") or interaction_meta.get("truncated")
                    ),
                    "stop_outcome": interaction_meta.get("stop_outcome"),
                    "friction_events": vr.get("friction_events") or [],
                    "case_txt": case_txt,
                    "case_viz": case_viz.resolve() if case_viz else None,  # abs; made relative to --out later
                    "exception": (r.get("exception_info") or {}).get("exception_type") if r.get("exception_info") else None,
                })
    return rows


def split_case(case_txt: str) -> tuple[str, str]:
    """Split CASE.txt into (persona_block, task_block) for display."""
    persona, task = "", ""
    # persona profile section
    m = re.search(r"(# Persona Profile.*?)(?=\n# |\Z)", case_txt, re.S)
    if m:
        persona = m.group(1).strip()
    # the task/question section
    m2 = re.search(r"(# (?:Your Question|The Task|Task|Your Task).*?)(?=\n----- |\Z)", case_txt, re.S)
    if m2:
        task = m2.group(1).strip()
    if not task:
        # fall back: text after USER marker
        m3 = re.search(r"----- USER -----\s*(.*?)(?=\n----- |\Z)", case_txt, re.S)
        if m3:
            task = m3.group(1).strip()[:1500]
    return persona[:2000], task[:2000]


# ── rendering ──────────────────────────────────────────────────────────────
def esc(s) -> str:
    return html.escape(str(s)) if s is not None else ""


def fmt_reward(r):
    if not isinstance(r, (int, float)):
        return '<span class="r-na">—</span>'
    cls = "r-hi" if r >= 0.75 else "r-mid" if r >= 0.5 else "r-lo"
    return f'<span class="{cls}">{r:.2f}</span>'


def fmt_secs(s):
    return f"{s:.0f}s" if isinstance(s, (int, float)) else "—"


def _load_viz_case():
    """Import the harbor case viewer so we can inline its full trajectory rendering
    (chat conversation + token split). Returns the module or None if unavailable."""
    import importlib.util
    vc_path = REPO_ROOT / "src" / "harbor" / "viz_case.py"
    try:
        spec = importlib.util.spec_from_file_location("viz_case", vc_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def render(rows: list[dict], out: Path) -> None:
    vc = _load_viz_case()
    graded = [r for r in rows if isinstance(r["reward"], (int, float))]
    avg = sum(r["reward"] for r in graded) / len(graded) if graded else 0
    n_jobs = len({r["job"] for r in rows})

    # category aggregation
    cats: dict[str, list[float]] = {}
    for r in graded:
        cats.setdefault(r["category"], []).append(r["reward"])
    cat_rows = sorted(((c, len(v), sum(v) / len(v)) for c, v in cats.items()),
                      key=lambda x: -x[1])

    # reward histogram buckets
    buckets = [0] * 5  # 0-.2 .2-.4 .4-.6 .6-.8 .8-1
    for r in graded:
        buckets[min(int(r["reward"] * 5), 4)] += 1
    bmax = max(buckets) or 1

    # collect all rubric dimensions seen (eval method)
    dims: dict[str, str] = {}
    for r in rows:
        for item in r["rubric"]:
            if isinstance(item, dict) and item.get("key"):
                dims.setdefault(item["key"], item.get("question", ""))

    # ---- build trial detail cards ----
    # Group trials BY JOB (timestamped batch). Each job becomes a collapsible group
    # holding its cases. Jobs sorted newest-first by name (persona-<UTC timestamp>).
    by_job: dict[str, list[str]] = {}
    job_rewards: dict[str, list[float]] = {}
    for i, r in enumerate(sorted(rows, key=lambda x: (x["job"], x["category"]))):
        persona, task = split_case(r["case_txt"])
        q_rows = ""
        binary_questionnaire = r["questionnaire_scale"] == ["0", "1", "unsure"]
        hybrid_questionnaire = isinstance(r["questionnaire_scale"], dict)
        for k, cell in (r["quest"] or {}).items():
            sc = cell.get("score") if isinstance(cell, dict) else cell
            status = cell.get("status") if isinstance(cell, dict) else None
            cell_scale = cell.get("scale") if isinstance(cell, dict) else None
            rs = cell.get("reason", "") if isinstance(cell, dict) else ""
            qtext = next(
                (
                    it.get("question", "")
                    for it in r["rubric"]
                    if isinstance(it, dict) and it.get("key") == k
                ),
                "",
            )
            if not qtext:  # task shipped no rubric.json -> eval.py used the default questionnaire
                qtext = DEFAULT_QUESTIONS.get(k, "")
            if hybrid_questionnaire and cell_scale == "atomic":
                score_label = str(status or sc)
                bar = 100 if score_label == "PASS" else 0
                score_cell = (
                    f'<b class="binary-score score-{esc(score_label)}">'
                    f'{esc(score_label)}</b>'
                    f'<div class="bar"><i style="width:{bar}%"></i></div>'
                )
            elif hybrid_questionnaire:
                bar = int(((sc - 1) / 4) * 100) if isinstance(sc, (int, float)) else 0
                score_cell = (
                    f'<b>{esc(sc)}</b>/5'
                    f'<div class="bar"><i style="width:{bar}%"></i></div>'
                )
            elif binary_questionnaire:
                score_label = str(sc)
                bar = 100 if sc in (1, "1") else 0
                score_cell = (
                    f'<b class="binary-score score-{esc(score_label)}">{esc(score_label)}</b>'
                    f'<div class="bar"><i style="width:{bar}%"></i></div>'
                )
            else:
                bar = int((sc / 5) * 100) if isinstance(sc, (int, float)) else 0
                score_cell = (
                    f'<b>{esc(sc)}</b>/5'
                    f'<div class="bar"><i style="width:{bar}%"></i></div>'
                )
            q_rows += (f'<tr><td class="dim">{esc(k)}</td>'
                       f'<td class="qq">{esc(qtext)}</td>'
                       f'<td class="sc">{score_cell}</td>'
                       f'<td class="rsn">{esc(rs)}</td></tr>')
        if not q_rows:
            q_rows = '<tr><td colspan="4" class="muted">no questionnaire (binary pass/fail or ungraded)</td></tr>'
        if binary_questionnaire:
            coverage = r.get("decision_coverage")
            coverage_text = f"{coverage:.0%}" if isinstance(coverage, (int, float)) else "—"
            eval_title = (
                "trajectory experience (0 / 1 / unsure; unsure excluded from score)"
                f" · decision coverage {coverage_text}"
            )
        else:
            eval_title = "satisfaction rubric (score 1–5 per dimension, reward = mean)"
        viz_link = f'<a href="{esc(r["case_viz"])}" target="_blank">standalone case-viz ↗</a>' if r["case_viz"] else '<span class="muted">no case-viz</span>'
        exc = f'<span class="exc">⚠ {esc(r["exception"])}</span>' if r["exception"] else ""
        exclusion = ""
        if r.get("evaluation_eligible") is False:
            exclusion = (
                '<span class="exc">excluded from aggregates'
                f'{": " + esc(r.get("evaluation_exclusion_reason")) if r.get("evaluation_exclusion_reason") else ""}'
                '</span>'
            )
        # Inline the FULL trajectory (chat conversation + token split + persona) right
        # here, via the harbor case viewer — no need to open a separate page.
        traj = ""
        if vc is not None:
            try:
                t = vc.parse_trial(r["trial_dir"])
                conv = vc.render_conversation(t)
                stats = vc.render_stats(t)
                env = vc.render_env(t)   # Dockerfile + environment config
                # task instruction (the task prompt the agent was given) — collapsible
                instr = t.get("task_instruction")
                task_blk = (f'<details class="promptbox"><summary>📋 Task prompt '
                            f'<span class="muted">(the instruction the driver was given)</span></summary>'
                            f'<pre class="code">{esc(instr)}</pre></details>') if instr else ""
                # the ACTUAL injected persona = the driver's system prompt — collapsible
                inj = t.get("injected_persona")
                persona_blk = (f'<details class="promptbox"><summary>🧑 Persona system prompt '
                               f'<span class="muted">{esc(vc._persona_headline(inj))}</span></summary>'
                               f'<pre class="code">{esc(inj)}</pre></details>') if inj else ""
                # the full satisfaction-grading process (what the judge saw + its raw reply)
                g = t.get("grading") or {}
                grading_blk = ""
                if g.get("prompt"):
                    grading_blk = (
                        f'<details class="promptbox"><summary>⚖️ How it was graded '
                        f'<span class="muted">(the judge, in character as the persona, was asked this)</span></summary>'
                        f'<div style="padding:0 13px 13px">'
                        f'<div class="df-h">Judge prompt</div><pre class="code">{esc(g["prompt"])}</pre>'
                        f'<div class="df-h">Judge raw reply</div><pre class="code">{esc(g.get("raw_reply",""))}</pre>'
                        f'</div></details>')
                # Conversation + stats are inline; the long prompts are collapsible above.
                traj = (f'{task_blk}'
                        f'{persona_blk}'
                        f'<div class="env-inline"><h4>🖥️ Environment</h4>{env}</div>'
                        f'{stats}'
                        f'{grading_blk}'
                        f'<div class="conv-inline"><h4>💬 Conversation '
                        f'<span class="muted">({t["n_persona_turns"]} persona turns ↔ '
                        f'{t["n_copilot_sessions"]} copilot sessions)</span></h4>{conv}</div>')
            except Exception as e:
                traj = f'<div class="muted">trajectory unavailable: {esc(e)}</div>'
        by_job.setdefault(r["job"], []).append(f'''
<details class="trial" data-cat="{esc(r["category"])}" data-kind="{esc(r["kind"])}" data-reward="{r["reward"] if isinstance(r["reward"],(int,float)) else -1}">
  <summary>
    <span class="cat">{esc(r["category"])}</span>
    <span class="tname">{esc(r["task"])}</span>
    <span class="kind">{esc(r["kind"])}</span>
    <span class="model">{esc(r["model"])}</span> {exc} {exclusion}
  </summary>
  <div class="body">
    <h4>✅ Evaluation — {eval_title}</h4>
    <table class="qtab"><tr><th>dimension</th><th>question asked</th><th>score</th><th>grader's reason</th></tr>{q_rows}</table>
    <div class="meta">
      <span>⏱ env {fmt_secs(r["t_env"])} · setup {fmt_secs(r["t_setup"])} · <b>exec {fmt_secs(r["t_exec"])}</b></span>
      <span>🔢 in {esc(r["in_tok"] or '—')} · cache {esc(r["cache_tok"] or '—')} · out {esc(r["out_tok"] or '—')} tok</span>
      <span>💲 {('$'+format(r["cost"],'.4f')) if isinstance(r["cost"],(int,float)) else '—'}</span>
      <span>🤖 {esc(r["agent"])} {esc(r["agent_ver"])}</span>
      <span>🏁 {esc(r.get("stop_outcome") or "—")}</span>
      <span>{viz_link}</span>
    </div>
    {traj}
  </div>
</details>''')
        if isinstance(r["reward"], (int, float)):
            job_rewards.setdefault(r["job"], []).append(r["reward"])

    # Assemble the per-JOB groups (newest first). Each job = one collapsible batch with
    # its timestamp, case count, and avg reward, holding that job's trial cards.
    def job_when(job_name: str) -> str:
        ts = job_name.replace("persona-", "")
        try:
            return datetime.strptime(ts, "%Y%m%dT%H%M%SZ").strftime("%Y-%m-%d %H:%M UTC")
        except Exception:
            return ts
    job_groups = []
    for gi, job in enumerate(sorted(by_job, reverse=True)):
        cards = by_job[job]
        rws = job_rewards.get(job, [])
        avg_r = sum(rws) / len(rws) if rws else None
        # only the 3 most recent jobs start expanded; the rest are collapsed to keep
        # the page short (click to open).
        op = " open" if gi < 3 else ""
        job_groups.append(
            f'<details class="jobgrp"{op}>'
            f'<summary><span class="jg-name">🗂️ {esc(job)}</span>'
            f'<span class="jg-when">{esc(job_when(job))}</span>'
            f'<span class="jg-n">{len(cards)} case{"s" if len(cards)!=1 else ""}</span>'
            f'</summary><div class="jg-body">{"".join(cards)}</div></details>')
    trial_cards = job_groups

    cat_table = "".join(
        f'<tr><td>{esc(c)}</td><td>{n}</td><td>{fmt_reward(a)}</td>'
        f'<td><div class="bar wide"><i style="width:{int(a*100)}%"></i></div></td></tr>'
        for c, n, a in cat_rows)

    hist = "".join(
        f'<div class="hcol"><div class="hbar" style="height:{int(b/bmax*100)}%"></div>'
        f'<div class="hlbl">{lbl}</div><div class="hn">{b}</div></div>'
        for b, lbl in zip(buckets, ["0–.2", ".2–.4", ".4–.6", ".6–.8", ".8–1"]))

    dim_list = "".join(f'<tr><td class="dim">{esc(k)}</td><td>{esc(v)}</td></tr>' for k, v in sorted(dims.items()))

    cat_opts = "".join(f'<option value="{esc(c)}">{esc(c)} ({n})</option>' for c, n, _ in cat_rows)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.format(
        n_jobs=n_jobs, n_trials=len(rows),
        n_cli=len([r for r in rows if r["kind"] == "CLI"]),
        n_gui=len([r for r in rows if r["kind"] == "GUI"]),
        cat_opts=cat_opts, trials="".join(trial_cards),
        vc_css=(vc.CSS if vc else ""),
    ), encoding="utf-8")
    print(f"[report] {len(rows)} trials ({len(graded)} graded) across {n_jobs} jobs, "
          f"{len(cats)} categories, {len(dims)} eval dimensions -> {out}")


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Persona × Copilot — full report</title>
<style>
:root{{--bg:#0d1117;--card:#161b22;--bd:#30363d;--fg:#e6edf3;--mut:#8b949e;--hi:#3fb950;--mid:#d29922;--lo:#f85149;--ac:#58a6ff}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 -apple-system,Segoe UI,Roboto,sans-serif}}
.wrap{{max-width:1280px;margin:0 auto;padding:24px}}
h1{{font-size:22px;margin:0 0 4px}}.sub{{color:var(--mut);margin:0 0 20px}}
h2{{font-size:16px;margin:28px 0 10px;border-bottom:1px solid var(--bd);padding-bottom:6px}}
h4{{margin:14px 0 6px;font-size:13px;color:var(--ac)}}
.cards{{display:flex;gap:12px;flex-wrap:wrap}}
.kpi{{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:14px 18px;min-width:120px}}
.kpi b{{font-size:24px;display:block}}.kpi span{{color:var(--mut);font-size:12px}}
table{{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--bd);border-radius:8px;overflow:hidden}}
th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid var(--bd);vertical-align:top}}
th{{background:#1c2330;font-size:12px;color:var(--mut)}}
.bar{{background:#21262d;border-radius:3px;height:6px;margin-top:3px;overflow:hidden}}.bar i{{display:block;height:100%;background:var(--ac)}}
.bar.wide{{height:8px}}
.r-hi,.tag.hi span{{color:var(--hi)}}.r-mid,.tag.mid span{{color:var(--mid)}}.r-lo,.tag.lo span{{color:var(--lo)}}.r-na,.muted{{color:var(--mut)}}
.hist{{display:flex;gap:18px;align-items:flex-end;height:120px;background:var(--card);border:1px solid var(--bd);border-radius:8px;padding:16px}}
.hcol{{flex:1;text-align:center;display:flex;flex-direction:column;justify-content:flex-end;height:100%}}
.hbar{{background:var(--ac);border-radius:3px 3px 0 0;min-height:2px}}.hlbl{{font-size:11px;color:var(--mut);margin-top:4px}}.hn{{font-size:12px;font-weight:600}}
.jobgrp{{border:1px solid var(--bd);border-radius:11px;margin:0 0 16px;background:#11151c;overflow:hidden}}
.jobgrp>summary{{cursor:pointer;padding:13px 16px;display:flex;align-items:center;gap:14px;list-style:none;background:#161b22}}
.jobgrp>summary::-webkit-details-marker{{display:none}}
.jobgrp>summary::before{{content:"▸";color:var(--mut);transition:transform .12s}}
.jobgrp[open]>summary::before{{transform:rotate(90deg)}}
.jobgrp>summary:hover{{background:#1b2230}}
.jg-name{{font-weight:700;font-family:ui-monospace,monospace;font-size:13px}}
.jg-when{{color:var(--mut);font-size:12px}}
.jg-n{{color:var(--ac);font-size:12px;font-weight:600}}
.jg-r{{margin-left:auto;font-size:12px;font-family:ui-monospace,monospace}}
.jg-body{{padding:10px 14px}}
.trial{{background:var(--card);border:1px solid var(--bd);border-radius:8px;margin:8px 0}}
.trial summary{{cursor:pointer;padding:10px 14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}}
.trial summary::-webkit-details-marker{{display:none}}
.tag{{font-weight:700;min-width:42px}}.cat{{background:#1f2937;color:#9 db;padding:1px 8px;border-radius:10px;font-size:12px;color:var(--ac)}}
.tname{{font-family:ui-monospace,monospace;font-size:12px}}.kind,.model{{font-size:11px;color:var(--mut)}}
.exc{{color:var(--lo);font-size:12px}}
.body{{padding:4px 16px 16px;border-top:1px solid var(--bd)}}
.cols{{display:flex;gap:16px}}.col{{flex:1;min-width:0}}
pre{{background:#0d1117;border:1px solid var(--bd);border-radius:6px;padding:10px;white-space:pre-wrap;word-break:break-word;font-size:12px;max-height:280px;overflow:auto}}
.qtab td.dim{{color:var(--ac);font-weight:600;white-space:nowrap}}.qtab td.qq{{color:var(--mut);font-size:12px}}.qtab td.sc{{white-space:nowrap}}.qtab td.rsn{{font-size:12px}}
.binary-score{{display:inline-block;min-width:48px}}.score-1{{color:var(--hi)}}.score-0{{color:var(--lo)}}.score-unsure{{color:var(--mut)}}
.meta{{display:flex;gap:18px;flex-wrap:wrap;margin-top:12px;font-size:12px;color:var(--mut)}}.meta b{{color:var(--fg)}}
.controls{{display:flex;gap:10px;margin:10px 0;flex-wrap:wrap}}
select,input{{background:var(--card);color:var(--fg);border:1px solid var(--bd);border-radius:6px;padding:6px 10px}}
a{{color:var(--ac)}}
.traj{{margin-top:12px;border:1px solid var(--bd);border-radius:8px;background:#0d0f15}}
.promptbox{{border:1px solid var(--bd);border-radius:8px;margin:0 0 10px;background:#11151c}}
.promptbox>summary{{cursor:pointer;padding:9px 13px;font-weight:600;font-size:13px;list-style:none;display:flex;gap:8px;align-items:baseline}}
.promptbox>summary::-webkit-details-marker{{display:none}}
.promptbox>summary::before{{content:"▸";color:var(--mut);font-size:11px}}
.promptbox[open]>summary::before{{content:"▾"}}
.promptbox>summary:hover{{background:#161b22}}
.promptbox .muted{{font-weight:400;font-size:12px}}
.promptbox pre{{margin:0 13px 13px;max-height:420px;overflow:auto}}
.traj>summary{{cursor:pointer;padding:9px 12px;font-weight:600;color:var(--ac);list-style:none}}
.traj>summary::-webkit-details-marker{{display:none}}
.traj-b{{padding:10px 12px;border-top:1px solid var(--bd)}}
/* inlined viz_case styles for the chat trajectory + token panels */
{vc_css}
</style></head><body><div class="wrap">
<h1>Persona × Copilot — full evaluation report</h1>
<p class="sub">Every harbor run, with task detail, persona, category breakdown, and the satisfaction-rubric scores + reasons.</p>

<h2>Overview</h2>
<div class="cards">
  <div class="kpi"><b>{n_jobs}</b><span>batches</span></div>
  <div class="kpi"><b>{n_trials}</b><span>cases</span></div>
  <div class="kpi"><b>{n_cli} / {n_gui}</b><span>CLI / GUI</span></div>
</div>

<h2>Runs by batch <span class="muted">(click to expand)</span></h2>
<div class="controls">
  <select id="fcat" onchange="flt()"><option value="">all categories</option>{cat_opts}</select>
  <select id="fr" onchange="flt()"><option value="">any reward</option><option value="0.75">≥ 0.75</option><option value="0.5">≥ 0.5</option><option value="0.25">≥ 0.25</option><option value="lo">&lt; 0.5</option></select>
  <input id="fq" placeholder="filter task name…" oninput="flt()">
</div>
{trials}
<script>
function flt(){{
  var c=fcat.value, r=fr.value, q=fq.value.toLowerCase();
  document.querySelectorAll('.trial').forEach(function(t){{
    var rew=parseFloat(t.dataset.reward), ok=true;
    if(c && t.dataset.cat!==c) ok=false;
    if(r==='lo'){{ if(!(rew<0.5&&rew>=0)) ok=false; }} else if(r && !(rew>=parseFloat(r))) ok=false;
    if(q && t.querySelector('.tname').textContent.toLowerCase().indexOf(q)<0) ok=false;
    t.style.display=ok?'':'none';
  }});
}}
</script>
</div></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs-dir", action="append", default=None,
                    help="a jobs dir to scan (repeatable). default: data/jobs + data/jobs-archive")
    ap.add_argument("--job-pattern", action="append", default=None,
                    help="job directory glob to include (repeatable). default: persona-*")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    dirs = [Path(d) for d in args.jobs_dir] if args.jobs_dir else DEFAULT_DIRS
    rows = collect(dirs, args.job_pattern)
    if not rows:
        print("no trials found")
        return 1
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    # Make each case-viz link relative to the report's own location so file:// links
    # survive moving/copying the data/viz dir (portable, not machine-absolute).
    for r in rows:
        if r.get("case_viz"):
            r["case_viz"] = os.path.relpath(r["case_viz"], out.parent)
    render(rows, out)
    print(f"open: file://{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

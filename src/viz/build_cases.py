#!/usr/bin/env python3
"""build_cases.py — one self-contained HTML catalog of every GENERATED harbor CASE.

This views the task corpus we *generate* (under task/), NOT the jobs we run. It walks every
case dir (a dir with a task.toml), groups them by family / sub-skill, and for each case shows:

  • the task instruction (instruction.md, with the {{PERSONA}} placeholder left as-is),
  • the satisfaction rubric (environment/rubric.json) — the dimensions the persona is asked,
  • task.toml metadata (image, verification command, env),
  • the environment files present (Dockerfile, setup scripts, seed data, tests/test.sh).

So you can browse "what cases exist, in which family, asking what, graded how" at a glance.

Self-contained (no server, no assets). Scans task/ by default (skips _archive/).

Usage:
    python3 src/viz/build_cases.py                 # task/ -> data/viz/cases.html
    python3 src/viz/build_cases.py --task-dir D --out path.html
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TASKS = REPO_ROOT / "task"
DEFAULT_OUT = REPO_ROOT / "data" / "viz" / "cases.html"

FAMILY_DESC = {
    "A-Development": "Writing and changing code — implementing features and edits that span multiple files, or scaffolding a new project from an empty workspace.",
    "B-Exploration": "Understanding an unfamiliar codebase — answering questions about it, locating where things live, tracing how code flows, and summarizing architecture before any change is made.",
    "C-Diagnostics": "Diagnosing failures and performance problems — reading logs, root-causing flaky or failing tests, and profiling slow code to find the bottleneck.",
    "D-Execution": "Running the tooling around code — git operations, branch/PR management, release steps, and executing project scripts, rather than editing source.",
    "E-Communication": "Explaining and documenting work for humans — writing changelogs, PR descriptions, and clear explanations of how a piece of code works.",
    "F-Verification": "Testing and reviewing for correctness — writing unit tests, reviewing diffs, triaging test failures, and hunting for edge cases the code mishandles.",
    "G-Environment": "Getting a project to build and run — installing dependencies, setting up the toolchain, and making the environment reproducible from scratch.",
    "H-Sandbox": "Quick, self-contained one-offs — probing an API, writing a throwaway data script, spiking a prototype, or a fast sanity check, with no large repo involved.",
}

# One-line description per sub-skill (27), grouped by family for readability.
SUB_DESC = {
    # A-Development
    "cross-file-change": "Make a coherent change that touches several files at once (rename, refactor, thread a new param), keeping everything consistent.",
    "greenfield-scaffold": "Start from an empty /app and a goal statement; scaffold the project structure, entry points, and a working skeleton from scratch.",
    # B-Exploration
    "architecture-summary": "Read a real repo and summarize its high-level architecture: the major modules, how they fit together, and the data/control flow.",
    "call-site-trace": "Follow a function or symbol through the codebase — who calls it, what it calls, and how a value propagates across call sites.",
    "codebase-qa": "Answer a concrete question about an unfamiliar codebase by reading it (where/why/how), grounded in the actual source.",
    "external-lookup": "Find and apply information from outside the immediate code — docs, a dependency's API, or an external reference — to answer the task.",
    "locate-symbol": "Pinpoint where a specific symbol (function, class, constant, config key) is defined or used in a real repo.",
    # C-Diagnostics
    "flaky-test-diagnosis": "Root-cause a test that passes and fails non-deterministically — find the source of the flakiness (timing, order, shared state).",
    "log-triage": "Read a log dump or stack trace and identify the actual failure and its likely cause, separating signal from noise.",
    "perf-profiling": "Profile slow code, locate the hotspot/bottleneck, and explain what makes it slow (and ideally how to fix it).",
    # D-Execution
    "branch-pr-management": "Drive branch and pull-request workflow — create/switch branches, open or update a PR, resolve the right state via git.",
    "git-operations": "Perform a specific git task over a synthesized history — bisect, cherry-pick, revert, reword, or untangle a commit graph.",
    "release-ops": "Carry out release steps — version bumps, tagging, and the mechanics of cutting a release.",
    "run-script": "Execute the project's scripts/commands correctly and act on their output, rather than editing source.",
    # E-Communication
    "changelog": "Turn a set of changes into a clear, user-facing changelog entry at the right level of detail.",
    "code-explanation": "Explain a tricky piece of real code in plain language — what it does, why, and the non-obvious parts.",
    "pr-description": "Write a complete pull-request description: what changed, why, and how to review/verify it.",
    # F-Verification
    "code-review": "Review a diff for correctness, risks, and quality, and give actionable feedback like a careful reviewer.",
    "edge-case-hunting": "Probe code with deliberately tricky inputs to surface boundary bugs (empty, overflow, unicode, off-by-one) it mishandles.",
    "test-triage": "Given failing tests, decide what's actually broken — the code under test vs. the test itself — and explain why.",
    "write-unit-tests": "Write focused, meaningful unit tests that exercise the real behavior and edge cases of a function or module.",
    # G-Environment
    "env-setup": "Pull a real repo and make it installable/importable — install its declared deps and prove the environment actually works.",
    "toolchain-setup": "Set up the language/tooling (interpreter, package manager, linters, build) so the project can be built and run reproducibly.",
    # H-Sandbox
    "api-probe": "Call an API or library in a small sandbox to discover or confirm its behavior, then report what it does.",
    "data-script": "Write a quick, self-contained data-processing script (parse/transform/aggregate) that produces the required output.",
    "prototype-spike": "Spike a small prototype to validate an approach quickly, prioritizing a working result over polish.",
    "quick-check": "A fast, self-contained sanity check or one-off computation with a clear, verifiable answer.",
}


def esc(s) -> str:
    return html.escape(str(s)) if s is not None else ""


def md(text: str) -> str:
    """Tiny, safe markdown→HTML for instruction.md: headings, bold, lists, code blocks,
    blockquotes, inline code. Everything is escaped first, so no HTML injection."""
    if not text:
        return '<span class="muted">—</span>'
    # pull out fenced code blocks first
    blocks: list[str] = []
    def stash(m):
        blocks.append(m.group(1))
        return f"\x00{len(blocks)-1}\x00"
    text = re.sub(r"```[a-zA-Z]*\n?(.*?)```", stash, text, flags=re.S)

    out_lines, in_ul = [], False
    for raw in text.splitlines():
        line = esc(raw)
        # inline: bold, inline code
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        line = re.sub(r"`([^`]+)`", r"<code>\1</code>", line)
        h = re.match(r"(#{1,4})\s+(.*)", line)
        if h:
            if in_ul:
                out_lines.append("</ul>"); in_ul = False
            lvl = len(h.group(1))
            out_lines.append(f"<h{min(lvl+2,6)} class='md-h'>{h.group(2)}</h{min(lvl+2,6)}>")
            continue
        li = re.match(r"\s*[-*]\s+(.*)", line)
        if li:
            if not in_ul:
                out_lines.append("<ul class='md-ul'>"); in_ul = True
            out_lines.append(f"<li>{li.group(1)}</li>")
            continue
        if in_ul:
            out_lines.append("</ul>"); in_ul = False
        if re.match(r"\s*>\s+", line):
            out_lines.append(f"<blockquote>{re.sub(r'^\s*&gt;\s+','',line)}</blockquote>")
        elif line.strip() == "":
            out_lines.append("")
        else:
            out_lines.append(f"<p>{line}</p>")
    if in_ul:
        out_lines.append("</ul>")
    html_out = "\n".join(out_lines)
    # restore code blocks
    def unstash(m):
        return f"<pre class='md-code'>{esc(blocks[int(m.group(1))])}</pre>"
    return re.sub(r"\x00(\d+)\x00", unstash, html_out)


def read(p: Path, limit: int = 6000) -> str:
    try:
        return p.read_text(errors="ignore")[:limit]
    except Exception:
        return ""


def analyze_env(d: Path) -> dict:
    """Describe a case's environment: real-repo vs synthesized, which repo, base image,
    install steps, smoke-check, and the Dockerfile text."""
    import re
    envdir = d / "environment"
    dockerfile = read(envdir / "Dockerfile", 4000)
    info = {
        "kind": "synthesized",          # real-repo | synthesized
        "repo": "",                     # e.g. alembic
        "base_image": "",               # FROM ...
        "apt": [],                      # system packages
        "installs": [],                 # pip/npm install lines
        "smoke": "",                    # import/run smoke-check
        "dockerfile": dockerfile,
        "files": sorted(p.name for p in envdir.glob("*")) if envdir.exists() else [],
    }
    # repo snapshot present? -> real-repo, derive its name
    repo = envdir / "repo"
    if repo.is_dir():
        info["kind"] = "real-repo"
        name = ""
        for mf in ("pyproject.toml", "setup.cfg", "setup.py"):
            m = re.search(r'^\s*name\s*[=:]\s*["\']?([A-Za-z0-9_.\-]+)', read(repo / mf, 3000), re.M)
            if m and m.group(1) not in ("NAME", "name", "your-package", "package"):
                name = m.group(1)
                break
        if not name:  # fall back to a top README's first word
            rd = next(iter(repo.glob("README*")), None)
            if rd:
                first = read(rd, 200).strip().split()
                name = first[0] if first else ""
        info["repo"] = name
    # parse Dockerfile
    m = re.search(r"^FROM\s+(\S+)", dockerfile, re.M)
    if m:
        info["base_image"] = m.group(1)
    for line in dockerfile.splitlines():
        ls = line.strip()
        if "apt-get install" in ls:
            # take only the package list between `install ...` and the next `&&`/cleanup
            seg = ls.split("apt-get install", 1)[1].split("&&")[0]
            pkgs = [p for p in re.split(r"\s+", seg)
                    if p and not p.startswith("-")]
            info["apt"] = pkgs[:8]
        if re.search(r"(pip|npm|poetry|uv)\s+install", ls):
            info["installs"].append(ls[:120])
        if "import" in ls and ("smoke" in ls.lower() or "python -c" in ls):
            info["smoke"] = ls[:160]
    info["installs"] = info["installs"][:4]
    return info


def collect(task_dir: Path) -> list[dict]:
    cases = []
    for toml in sorted(task_dir.rglob("task.toml")):
        if "_archive" in toml.parts:
            continue
        d = toml.parent
        rel = d.relative_to(task_dir)
        parts = rel.parts
        family = parts[0] if len(parts) >= 1 else "?"
        sub = parts[1] if len(parts) >= 2 else "?"
        # rubric
        rubric = []
        rj = d / "environment" / "rubric.json"
        if rj.exists():
            try:
                rubric = json.loads(rj.read_text())
            except Exception:
                rubric = []
        # task.toml fields (cheap parse)
        toml_txt = read(toml, 2000)
        def field(name):
            import re
            m = re.search(rf'^{name}\s*=\s*"?([^"\n]+)"?', toml_txt, re.M)
            return m.group(1).strip() if m else ""
        # environment analysis (repo / base image / installs / smoke / dockerfile)
        envdir = d / "environment"
        env = analyze_env(d)
        cases.append({
            "family": family,
            "sub": sub,
            "name": d.name,
            "rel": str(rel),
            "desc": field("description"),
            "image": field("image"),
            "verify": field("command") or "tests/test.sh",
            "instruction": read(d / "instruction.md"),
            "rubric": rubric,
            "env": env,
            "env_files": env["files"],
            "has_dockerfile": (envdir / "Dockerfile").exists(),
            "has_test": (d / "tests" / "test.sh").exists(),
            "env_size_kb": sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) // 1024,
        })
    return cases


def render_tree(fam: dict) -> str:
    """A taxonomy tree: 8 families → sub-skills, each node showing case count and a
    real/synth split bar. Clicking a node filters the corpus below (reuses ffam/fsub)."""
    n_total = sum(len(cs) for subs in fam.values() for cs in subs.values())
    rows = [f'<div class="tree-root">🗂️ <b>{n_total}</b> cases · '
            f'<b>{len(fam)}</b> families · '
            f'<b>{sum(len(s) for s in fam.values())}</b> sub-skills</div>']
    for f in sorted(fam):
        subs = fam[f]
        fn = sum(len(v) for v in subs.values())
        f_real = sum(1 for cs in subs.values() for c in cs if c["env"]["kind"] == "real-repo")
        f_synth = fn - f_real
        rows.append(
            f'<div class="t-fam" onclick="pickFam(\'{esc(f)}\')">'
            f'<span class="t-tw">▸</span><span class="t-name">{esc(f)}</span>'
            f'<span class="t-desc">{esc(FAMILY_DESC.get(f,""))}</span>'
            f'<span class="t-n">{fn}</span>{_split_bar(f_real, f_synth)}</div>'
        )
        for sub in sorted(subs):
            cs = subs[sub]
            real = sum(1 for c in cs if c["env"]["kind"] == "real-repo")
            synth = len(cs) - real
            rows.append(
                f'<div class="t-sub" onclick="event.stopPropagation();pickSub(\'{esc(f)}\',\'{esc(f)}/{esc(sub)}\')">'
                f'<span class="t-elbow">└</span><span class="t-sname">{esc(sub)}</span>'
                f'<span class="t-sdesc">{esc(SUB_DESC.get(sub, ""))}</span>'
                f'<span class="t-n">{len(cs)}</span>{_split_bar(real, synth)}</div>'
            )
    legend = ('<div class="t-legend"><span class="lg real"></span> real repo '
              '&nbsp;&nbsp;<span class="lg synth"></span> synthesized</div>')
    return f'<details class="tree-box" open><summary class="tree-h">🌳 Task taxonomy tree {legend}</summary><div class="tree">{"".join(rows)}</div></details>'


def _split_bar(real: int, synth: int) -> str:
    tot = real + synth or 1
    rp = real / tot * 100
    return (f'<span class="t-bar" title="{real} real / {synth} synth">'
            f'<span class="b-real" style="width:{rp:.0f}%"></span>'
            f'<span class="b-synth" style="width:{100-rp:.0f}%"></span></span>')


def render(cases: list[dict], out: Path) -> None:
    # group by family -> sub
    fam: dict[str, dict[str, list[dict]]] = {}
    for c in cases:
        fam.setdefault(c["family"], {}).setdefault(c["sub"], []).append(c)

    # family/sub dropdown options (the family summary cards were replaced by the tree)
    fam_opts = ""
    sub_opts = ""
    for f in sorted(fam):
        n = sum(len(v) for v in fam[f].values())
        fam_opts += f'<option value="{esc(f)}">{esc(f)} ({n})</option>'
        for sub in sorted(fam[f]):
            sub_opts += f'<option value="{esc(f)}/{esc(sub)}" data-fam="{esc(f)}">{esc(sub)} ({len(fam[f][sub])})</option>'

    # body: family > sub > cases  (with global + per-family indices)
    body = ""
    gidx = 0
    for f in sorted(fam):
        subs = fam[f]
        fn = sum(len(v) for v in subs.values())
        fidx = 0
        body += f'<h2 id="{esc(f)}" class="famh">{esc(f)} <span class="muted">· {esc(FAMILY_DESC.get(f,""))} · {fn} cases</span></h2>'
        for sub in sorted(subs):
            cs = subs[sub]
            body += f'<h3 class="subh" data-sub="{esc(f)}/{esc(sub)}">{esc(sub)} <span class="muted">({len(cs)})</span></h3>'
            for c in cs:
                gidx += 1
                fidx += 1
                rubric_rows = "".join(
                    f'<tr><td class="dim">{esc(it.get("key",""))}</td><td>{esc(it.get("question",""))}</td></tr>'
                    for it in c["rubric"] if isinstance(it, dict))
                if not rubric_rows:
                    rubric_rows = '<tr><td colspan="2" class="muted">no rubric (binary pass/fail)</td></tr>'
                env = c["env"]
                env_chips = " ".join(f'<span class="chip">{esc(x)}</span>' for x in env["files"])
                # environment summary line
                if env["kind"] == "real-repo":
                    env_kind = f'<span class="ek real">real repo</span> <b>{esc(env["repo"] or "?")}</b>'
                else:
                    env_kind = '<span class="ek synth">synthesized</span>'
                installs = "".join(f'<li><code>{esc(x)}</code></li>' for x in env["installs"])
                apt = " ".join(f'<span class="chip">{esc(x)}</span>' for x in env["apt"])
                smoke = f'<div class="erow">🔬 smoke-check: <code>{esc(env["smoke"])}</code></div>' if env["smoke"] else ""
                dockerfile_blk = (f'<details class="df"><summary>Dockerfile</summary>'
                                  f'<pre>{esc(env["dockerfile"])}</pre></details>') if env["dockerfile"] else ""
                # repo badge in the summary line for quick scanning
                repo_badge = f'<span class="rb">{esc(env["repo"])}</span>' if env["kind"] == "real-repo" and env["repo"] else ('<span class="rb synth">synth</span>')
                body += f'''
<details class="case" data-fam="{esc(f)}" data-sub="{esc(f)}/{esc(sub)}" data-name="{esc(c["name"])}" data-repo="{esc(env["repo"])}" data-kind="{esc(env["kind"])}">
  <summary>
    <span class="num">#{gidx}</span>
    <span class="kind-tag">{esc(sub)}</span>
    <span class="cname">{esc(c["name"])}</span>
    {repo_badge}
    <span class="cdesc">{esc(c["desc"])}</span>
    <span class="badges">{'🐳' if c["has_dockerfile"] else ''}{'✓test' if c["has_test"] else ''} · {esc(len(c["rubric"]))} dims · {c["env_size_kb"]}KB</span>
  </summary>
  <div class="cbody">
    <div class="ctop">#{gidx} · {esc(f)} #{fidx} · <code>{esc(c["rel"])}</code> · image <code>{esc(c["image"])}</code> · verify <code>{esc(c["verify"])}</code></div>
    <div class="cols">
      <div class="col">
        <h4>📋 Task (instruction.md)</h4>
        <div class="task-md">{md(c["instruction"])}</div>
      </div>
      <div class="col">
        <h4>✅ Satisfaction rubric — dimensions the persona is asked</h4>
        <table class="rtab"><tr><th>dimension</th><th>question</th></tr>{rubric_rows}</table>
        <h4>🖥️ Environment</h4>
        <div class="env">
          <div class="erow">{env_kind} · base <code>{esc(env["base_image"] or "?")}</code></div>
          {f'<div class="erow">📦 apt: {apt}</div>' if apt else ''}
          {f'<div class="erow">⚙️ installs:<ul>{installs}</ul></div>' if installs else ''}
          {smoke}
          <div class="erow">files: <div class="chips">{env_chips or '<span class="muted">—</span>'}</div></div>
          {dockerfile_blk}
        </div>
      </div>
    </div>
  </div>
</details>'''

    # env stats
    real = [c for c in cases if c["env"]["kind"] == "real-repo"]
    repos = sorted({c["env"]["repo"] for c in real if c["env"]["repo"]})
    repo_opts = "".join(f'<option value="{esc(r)}">{esc(r)}</option>' for r in repos)
    repo_list = ", ".join(esc(r) for r in repos) or "—"

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.format(
        n=len(cases), n_fam=len(fam),
        n_sub=sum(len(v) for v in fam.values()),
        tree=render_tree(fam), body=body,
        n_real=len(real), n_synth=len(cases) - len(real),
        n_repos=len(repos), repo_list=repo_list, repo_opts=repo_opts,
        fam_opts=fam_opts, sub_opts=sub_opts, n_total=len(cases),
    ), encoding="utf-8")
    print(f"[cases] {len(cases)} cases across {len(fam)} families, "
          f"{sum(len(v) for v in fam.values())} sub-skills -> {out}")


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Generated harbor cases</title>
<style>
:root{{--bg:#0d1117;--card:#161b22;--bd:#30363d;--fg:#e6edf3;--mut:#8b949e;--ac:#58a6ff;--gn:#3fb950}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 -apple-system,Segoe UI,Roboto,sans-serif}}
.wrap{{max-width:1240px;margin:0 auto;padding:24px}}
h1{{font-size:22px;margin:0 0 4px}}.sub{{color:var(--mut);margin:0 0 18px}}
h2{{font-size:17px;margin:30px 0 8px;border-bottom:1px solid var(--bd);padding-bottom:6px}}
h3{{font-size:14px;margin:18px 0 6px;color:var(--ac)}}
h4{{margin:12px 0 6px;font-size:13px;color:var(--ac)}}
.cards{{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px}}
.kpi{{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:12px 16px;min-width:150px}}
.kpi b{{font-size:22px;display:block}}.kpi span{{font-size:12px;font-weight:600}}.kpi em{{display:block;color:var(--mut);font-size:11px;font-style:normal}}
.muted{{color:var(--mut)}}
.case{{background:var(--card);border:1px solid var(--bd);border-radius:8px;margin:6px 0}}
.case summary{{cursor:pointer;padding:9px 14px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}}
.case summary::-webkit-details-marker{{display:none}}
.num{{font-family:ui-monospace,monospace;font-size:11px;color:var(--mut);min-width:38px}}
.kind-tag{{background:#2d2a4a;color:#b39ddb;border:1px solid #423d6b;border-radius:10px;padding:1px 9px;font-size:11px;font-weight:600;white-space:nowrap}}
.cname{{font-family:ui-monospace,monospace;font-size:12px;font-weight:600}}
.cdesc{{flex:1;color:var(--mut);font-size:12px;min-width:200px}}
.kpi{{cursor:pointer;transition:border-color .1s}}.kpi:hover{{border-color:var(--ac)}}.kpi.active{{border-color:var(--ac);background:#1c2742}}
.count{{color:var(--mut);font-size:12px;align-self:center;margin-left:auto}}
button{{background:var(--card);color:var(--fg);border:1px solid var(--bd);border-radius:6px;padding:6px 12px;cursor:pointer}}button:hover{{border-color:var(--ac)}}
.task-md{{background:#0d1117;border:1px solid var(--bd);border-radius:6px;padding:12px 14px;font-size:13px;max-height:420px;overflow:auto}}
.task-md .md-h{{margin:12px 0 4px;font-size:13px;color:var(--ac);border:none;padding:0}}
.task-md .md-h:first-child{{margin-top:0}}
.task-md p{{margin:4px 0}}.task-md .md-ul{{margin:4px 0;padding-left:20px}}.task-md li{{margin:2px 0}}
.task-md code{{background:#1c2330;border-radius:4px;padding:1px 5px;font-size:12px}}
.task-md .md-code{{background:#010409;border:1px solid var(--bd);border-radius:6px;padding:8px 10px;margin:6px 0;font-size:12px;white-space:pre-wrap}}
.task-md blockquote{{border-left:3px solid var(--ac);margin:6px 0;padding:2px 0 2px 12px;color:var(--fg)}}
.badges{{font-size:11px;color:var(--mut)}}
.cbody{{padding:4px 16px 14px;border-top:1px solid var(--bd)}}
.ctop{{font-size:12px;color:var(--mut);margin:8px 0}}.ctop code{{background:#0d1117;border:1px solid var(--bd);border-radius:4px;padding:1px 5px}}
.cols{{display:flex;gap:16px}}.col{{flex:1;min-width:0}}
pre{{background:#0d1117;border:1px solid var(--bd);border-radius:6px;padding:10px;white-space:pre-wrap;word-break:break-word;font-size:12px;max-height:340px;overflow:auto}}
table{{width:100%;border-collapse:collapse;background:#0d1117;border:1px solid var(--bd);border-radius:6px;overflow:hidden}}
th,td{{text-align:left;padding:6px 9px;border-bottom:1px solid var(--bd);vertical-align:top;font-size:12px}}
th{{background:#1c2330;color:var(--mut)}}.rtab td.dim{{color:var(--ac);font-weight:600;white-space:nowrap}}
.chips{{display:inline-flex;gap:5px;flex-wrap:wrap;vertical-align:middle}}.chip{{background:#1f2937;color:var(--ac);border-radius:10px;padding:1px 9px;font-size:11px}}
.rb{{background:#1d3a2e;color:var(--gn);border-radius:10px;padding:1px 8px;font-size:11px;font-family:ui-monospace,monospace}}.rb.synth{{background:#332a1d;color:#d29922}}
.env{{font-size:12px}}.erow{{margin:5px 0}}.erow code{{background:#0d1117;border:1px solid var(--bd);border-radius:4px;padding:1px 5px}}
.erow ul{{margin:4px 0 0;padding-left:18px}}.erow li{{margin:2px 0}}
.ek{{padding:1px 8px;border-radius:10px;font-size:11px;font-weight:600}}.ek.real{{background:#1d3a2e;color:var(--gn)}}.ek.synth{{background:#332a1d;color:#d29922}}
.df{{margin-top:8px}}.df summary{{cursor:pointer;color:var(--ac);font-size:12px}}.df pre{{margin-top:6px}}
.tree-box{{background:var(--card);border:1px solid var(--bd);border-radius:12px;margin:0 0 22px;overflow:hidden}}
.tree-h{{cursor:pointer;padding:13px 16px;font-weight:600;font-size:15px;list-style:none;display:flex;align-items:center;gap:14px}}
.tree-h::-webkit-details-marker{{display:none}}
.tree-h::before{{content:"▸";color:var(--mut);transition:transform .12s}}
.tree-box[open] .tree-h::before{{transform:rotate(90deg)}}
.t-legend{{margin-left:auto;font-size:12px;color:var(--mut);font-weight:400}}
.lg{{display:inline-block;width:11px;height:11px;border-radius:3px;vertical-align:-1px}}
.lg.real{{background:#3fb27f}}.lg.synth{{background:#d29922}}
.tree{{padding:6px 16px 16px}}
.tree-root{{color:var(--mut);font-size:13px;padding:4px 0 10px;border-bottom:1px solid var(--bd);margin-bottom:8px}}
.t-fam{{display:flex;align-items:center;gap:10px;padding:8px 6px;cursor:pointer;border-radius:7px;font-weight:600}}
.t-fam:hover{{background:#1b2030}}
.t-tw{{color:var(--mut);font-size:11px;width:12px}}
.t-name{{min-width:150px}}
.t-desc{{color:var(--mut);font-weight:400;font-size:12px;flex:1}}
.t-sub{{display:flex;align-items:center;gap:10px;padding:5px 6px 5px 30px;cursor:pointer;border-radius:7px;font-size:13px}}
.t-sub:hover{{background:#1b2030}}
.t-elbow{{color:var(--mut)}}
.t-sname{{min-width:170px;font-family:ui-monospace,monospace;font-size:12px;flex-shrink:0}}
.t-sdesc{{color:var(--mut);font-size:11.5px;flex:1;line-height:1.4}}
.t-n{{font-family:ui-monospace,monospace;font-size:12px;color:var(--mut);min-width:34px;text-align:right}}
.t-bar{{display:inline-flex;width:120px;height:9px;border-radius:5px;overflow:hidden;background:#11141c;border:1px solid var(--bd)}}
.b-real{{background:#3fb27f;height:100%}}.b-synth{{background:#d29922;height:100%}}
.controls{{position:sticky;top:0;background:var(--bg);padding:10px 0;display:flex;gap:10px;flex-wrap:wrap;z-index:5}}
select,input{{background:var(--card);color:var(--fg);border:1px solid var(--bd);border-radius:6px;padding:6px 10px}}
a{{color:var(--ac)}}
</style></head><body><div class="wrap">
<h1>Generated harbor cases</h1>
<p class="sub">The task corpus we generate (under <code>task/</code>): {n} cases across {n_fam} families / {n_sub} sub-skills. Click any case to see its task, rubric, and environment.</p>
<p class="sub">Click a tree node to filter, or use the dropdowns. {n_real} cases use a <b>real repo snapshot</b> ({n_repos} repos: {repo_list}); {n_synth} are <b>synthesized</b>.</p>
{tree}
<div class="controls">
  <select id="ffam" onchange="onFam()" title="task family"><option value="">▸ all families ({n_total})</option>{fam_opts}</select>
  <select id="fsub" onchange="flt()" title="task type"><option value="">▸ all task types ({n_sub})</option>{sub_opts}</select>
  <select id="frepo" onchange="flt()" title="which repo the env uses"><option value="">▸ any repo</option>{repo_opts}</select>
  <select id="fkind" onchange="flt()" title="environment kind"><option value="">▸ any env</option><option value="real-repo">real-repo env</option><option value="synthesized">synthesized env</option></select>
  <input id="q" placeholder="filter by case name…" oninput="flt()">
  <button onclick="reset()">clear</button>
  <span id="count" class="count"></span>
</div>
{body}
<script>
var ALL={n_total};
function pickFam(f){{ document.getElementById('ffam').value=f; onFam(); document.querySelector('.controls').scrollIntoView({{behavior:'smooth'}}); }}
function pickSub(f,fs){{ document.getElementById('ffam').value=f; onFam(); document.getElementById('fsub').value=fs; flt(); document.querySelector('.controls').scrollIntoView({{behavior:'smooth'}}); }}
function onFam(){{
  // sync sub-skill options to the chosen family
  var f=document.getElementById('ffam').value, fs=document.getElementById('fsub');
  fs.value="";
  Array.from(fs.options).forEach(function(o){{
    if(!o.value) return;
    o.style.display = (!f || o.dataset.fam===f) ? '' : 'none';
  }});
  flt();
}}
function reset(){{
  ['ffam','fsub','fkind','frepo'].forEach(function(id){{document.getElementById(id).value="";}});
  document.getElementById('q').value="";
  onFam();
}}
function flt(){{
  var f=document.getElementById('ffam').value, s=document.getElementById('fsub').value;
  var k=document.getElementById('fkind').value, rp=document.getElementById('frepo').value;
  var q=document.getElementById('q').value.toLowerCase();
  var shown=0;
  document.querySelectorAll('.case').forEach(function(c){{
    var ok=true;
    if(f && c.dataset.fam!==f) ok=false;
    if(s && c.dataset.sub!==s) ok=false;
    if(k && c.dataset.kind!==k) ok=false;
    if(rp && c.dataset.repo!==rp) ok=false;
    if(q && c.dataset.name.toLowerCase().indexOf(q)<0) ok=false;
    c.style.display = ok ? '' : 'none';
    if(ok) shown++;
  }});
  // hide family/sub headers that have no visible cases
  document.querySelectorAll('.famh,.subh').forEach(function(h){{
    var n=h.nextElementSibling, any=false;
    while(n && !n.classList.contains('famh') && !(h.classList.contains('subh')&&n.classList.contains('subh'))){{
      if(n.classList.contains('case') && n.style.display!=='none') any=true;
      n=n.nextElementSibling;
    }}
    h.style.display = any ? '' : 'none';
  }});
  // highlight active family card
  document.querySelectorAll('.kpi').forEach(function(k2){{
    k2.classList.toggle('active', f && k2.dataset.fam===f);
  }});
  document.getElementById('count').textContent = shown+' / '+ALL+' cases';
}}
flt();
</script>
</div></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task-dir", default=str(DEFAULT_TASKS))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    cases = collect(Path(args.task_dir))
    if not cases:
        print("no cases found")
        return 1
    out = Path(args.out)
    render(cases, out)
    print(f"open: file://{out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

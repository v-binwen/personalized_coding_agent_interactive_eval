#!/usr/bin/env python3
"""build_personas.py — visualize the developer-persona database.

The persona DB (persona/examples/personas_*.json) holds simulated developer users,
each with basic info (name/age/occupation), a Big-Five personality, and ~20 coding
preference dimensions (verbosity, trust, time-sensitivity, testing, …). This renders
ONE self-contained HTML: distribution charts across the whole DB + a searchable,
filterable, card list you can browse persona by persona.

Usage:
    python3 src/viz/build_personas.py                         # default DB -> data/viz/personas.html
    python3 src/viz/build_personas.py --db <file.json> --out <f.html>
    python3 src/viz/build_personas.py --limit 2000            # cap cards rendered (charts use all)
"""
from __future__ import annotations

import argparse
import html
import json
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB = REPO_ROOT / "UserSimulation" / "persona" / "examples" / "personas_10000.json"
if not DEFAULT_DB.exists():
    DEFAULT_DB = REPO_ROOT / "persona" / "examples" / "personas_10000.json"
DEFAULT_OUT = REPO_ROOT / "UserSimulation" / "data" / "viz" / "personas.html"
if not DEFAULT_OUT.parent.parent.exists():
    DEFAULT_OUT = REPO_ROOT / "data" / "viz" / "personas.html"

BIG_FIVE = ["trait", "emotion", "openness", "conscientiousness", "agreeableness"]
# friendly labels + the OCEAN dimension each Big-Five field maps to
BIG_FIVE_LABEL = {
    "trait": "extraversion (trait)", "emotion": "emotion",
    "openness": "openness", "conscientiousness": "conscientiousness",
    "agreeableness": "agreeableness",
}
# ALL 20 coding-preference dims (was a hand-picked 10 — now the full set)
CODING_DIMS = [
    "prompt_verbosity", "prompt_structure", "misleading_prior", "preferred_coding_language",
    "trust_in_agent", "time_sensitivity", "context_provision", "specification_completeness",
    "clarification_responsiveness", "review_granularity", "explanation_demand",
    "testing_preference", "documentation_preference", "code_style_strictness",
    "error_tolerance", "scope_stability", "tool_permission", "dependency_preference",
    "performance_sensitivity", "feedback_specificity",
]
# coding_specific.abstract: skill/expertise levels (was missing entirely)
ABSTRACT_DIMS = [
    "coding_expertise", "repo_expertise", "python_expertise", "java_expertise",
    "cpp_expertise", "javascript_expertise", "typescript_expertise",
]
# basic_information dims worth charting (id/name are unique -> skipped)
BASIC_DIMS = ["sex", "education", "occupation"]
# scenario_specific.<scenario>.<dim>
SCENARIO_DIMS = {
    "terminal": ["command_confirmation", "terminal_output_verbosity", "destructive_command_caution"],
    "vscode": ["edit_application_mode", "context_attachment", "chat_mode_preference"],
}


# A plain-language explainer for the Big-Five, shown in the HTML above its charts.
BIG_FIVE_INTRO = (
    "The <b>Big-Five</b> (a.k.a. <b>OCEAN</b>) is the standard psychology model of personality. "
    "Each persona is assigned a value on five independent traits, which drive how it talks to the "
    "agent and reacts to its work:"
    "<ul class='b5'>"
    "<li><b>Openness</b> (open / conventional) — willingness to try novel approaches vs. preferring proven ones.</li>"
    "<li><b>Conscientiousness</b> (organized / easygoing) — attention to detail, edge cases, and cleanliness.</li>"
    "<li><b>Extraversion</b> (extroverted / introverted, stored as <code>trait</code>) — social style: message length and how directly it engages.</li>"
    "<li><b>Agreeableness</b> (agreeable / critical) — cooperative vs. confrontational when it disagrees.</li>"
    "<li><b>Emotion</b> (calm / excited / anxious / sad / angry) — current affective state; sets the tone of feedback and tolerance for friction.</li>"
    "</ul>"
)


def esc(s) -> str:
    return html.escape(str(s)) if s is not None else ""


def load(db: Path) -> list[dict]:
    d = json.loads(db.read_text())
    return d["personas"] if isinstance(d, dict) and "personas" in d else d


def concrete(p: dict) -> dict:
    return (p.get("coding_specific") or {}).get("concrete") or {}


def abstract(p: dict) -> dict:
    return (p.get("coding_specific") or {}).get("abstract") or {}


def bar_chart(title: str, counter: Counter, total: int) -> str:
    """A horizontal bar chart for one categorical dimension."""
    rows = ""
    for val, n in counter.most_common():
        pct = n / total * 100 if total else 0
        rows += (f'<div class="ch-row"><span class="ch-l">{esc(val)}</span>'
                 f'<span class="ch-bar"><i style="width:{pct:.1f}%"></i></span>'
                 f'<span class="ch-n">{n} <span class="ch-p">({pct:.0f}%)</span></span></div>')
    return f'<div class="chart"><div class="ch-h">{esc(title)}</div>{rows}</div>'


def render(personas: list[dict], out: Path, db_name: str, card_limit: int) -> None:
    total = len(personas)

    # ---- distribution charts (over the WHOLE db), grouped by section ----
    def group(title, intro, items):
        body = "".join(items)
        intro_html = f'<p class="grp-intro">{intro}</p>' if intro else ""
        return f'<h3 class="grp-h">{esc(title)}</h3>{intro_html}<div class="charts">{body}</div>'

    # age, bucketed into decades
    age_c = Counter()
    for p in personas:
        a = p.get("basic_information", {}).get("age")
        age_c[f"{(a//10)*10}s" if isinstance(a, int) else "?"] += 1

    sections = []
    sections.append(group(
        "👤 Who they are",
        "Demographics of the simulated developers.",
        [bar_chart("age (by decade)", Counter(dict(sorted(age_c.items()))), total)] +
        [bar_chart(d, Counter(p.get("basic_information", {}).get(d) for p in personas), total)
         for d in BASIC_DIMS]))

    sections.append(group(
        "🧠 Big-Five personality (OCEAN)",
        BIG_FIVE_INTRO,
        [bar_chart(BIG_FIVE_LABEL[d], Counter(p.get("preference", {}).get(d) for p in personas), total)
         for d in BIG_FIVE]))

    sections.append(group(
        "⌨️ Coding preferences (all 20 dimensions)",
        "How each persona prefers to drive the coding agent.",
        [bar_chart(d.replace("_", " "), Counter(concrete(p).get(d) for p in personas), total)
         for d in CODING_DIMS]))

    sections.append(group(
        "🎓 Skill & expertise levels",
        "Each persona's self-rated competence — overall, on the repo, and per language.",
        [bar_chart(d.replace("_", " "), Counter(abstract(p).get(d) for p in personas), total)
         for d in ABSTRACT_DIMS]))

    scen_charts = []
    for scen, dims in SCENARIO_DIMS.items():
        for d in dims:
            c = Counter((p.get("scenario_specific", {}) or {}).get(scen, {}).get(d) for p in personas)
            scen_charts.append(bar_chart(f"{scen} · {d.replace('_', ' ')}", c, total))
    sections.append(group(
        "🖥️ Scenario-specific behavior",
        "Extra preferences that only apply in a terminal CLI vs a VS Code session.",
        scen_charts))

    charts = sections

    # ---- browsable cards (capped) ----
    cards = []
    for p in personas[:card_limit]:
        bi = p.get("basic_information", {})
        pr = p.get("preference", {})
        cc = concrete(p)
        pid = bi.get("id", "?")
        big5 = " · ".join(f'{esc(k)}:{esc(pr.get(k))}' for k in BIG_FIVE)
        # a compact, searchable blob of every coding dim
        coding_rows = "".join(
            f'<tr><td class="cd-k">{esc(k.replace("_"," "))}</td><td class="cd-v">{esc(v)}</td></tr>'
            for k, v in cc.items())
        searchblob = esc(" ".join(str(v) for v in (
            list(bi.values()) + list(pr.values()) + list(cc.values()))).lower())
        cards.append(f'''
<details class="pcard" data-search="{searchblob}" data-trait="{esc(pr.get("trait"))}" data-trust="{esc(cc.get("trust_in_agent"))}" data-lang="{esc(cc.get("preferred_coding_language"))}">
  <summary>
    <span class="pid">{esc(pid)}</span>
    <span class="pname">{esc(bi.get("name"))}</span>
    <span class="pmeta">{esc(bi.get("age"))} · {esc(bi.get("occupation"))}</span>
    <span class="ptags">{esc(pr.get("trait"))} · trust:{esc(cc.get("trust_in_agent"))} · {esc(cc.get("preferred_coding_language"))}</span>
  </summary>
  <div class="pbody">
    <div class="pcol">
      <h4>👤 Basic</h4>
      <table class="cdt">{"".join(f'<tr><td class="cd-k">{esc(k)}</td><td class="cd-v">{esc(v)}</td></tr>' for k,v in bi.items())}</table>
      <h4>🧠 Personality (Big-Five)</h4>
      <table class="cdt">{"".join(f'<tr><td class="cd-k">{esc(k)}</td><td class="cd-v">{esc(v)}</td></tr>' for k,v in pr.items())}</table>
    </div>
    <div class="pcol">
      <h4>⌨️ Coding preferences ({len(cc)} dims)</h4>
      <table class="cdt">{coding_rows}</table>
    </div>
  </div>
</details>''')

    capped = (f'<p class="note">Showing {min(card_limit,total):,} of {total:,} personas as cards '
              f'(charts use all {total:,}).</p>') if total > card_limit else ""

    # filter dropdown options
    traits = sorted({p.get("preference", {}).get("trait") for p in personas} - {None})
    langs = sorted({concrete(p).get("preferred_coding_language") for p in personas} - {None})
    trait_opts = "".join(f'<option value="{esc(t)}">{esc(t)}</option>' for t in traits)
    lang_opts = "".join(f'<option value="{esc(l)}">{esc(l)}</option>' for l in langs)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.format(
        total=f"{total:,}", db=esc(db_name),
        charts="".join(charts), cards="".join(cards), capped=capped,
        trait_opts=trait_opts, lang_opts=lang_opts,
    ), encoding="utf-8")
    print(f"[personas] {total} personas from {db_name} -> {out}")
    print(f"open: file://{out.resolve()}")


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Persona database</title><style>
:root{{--bg:#0d1117;--card:#161b22;--bd:#30363d;--fg:#e6edf3;--mut:#8b949e;--ac:#58a6ff;--gn:#3fb950}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}}
.wrap{{max-width:1200px;margin:0 auto;padding:26px 20px 80px}}
h1{{font-size:22px;margin:0 0 4px}}
.sub{{color:var(--mut);font-size:13px;margin:0 0 20px}}
.sub code{{background:var(--card);padding:1px 6px;border-radius:5px}}
h2{{font-size:16px;margin:26px 0 12px;border-bottom:1px solid var(--bd);padding-bottom:6px}}
.grp-h{{font-size:14px;margin:24px 0 4px;color:var(--ac)}}
.grp-intro{{color:var(--mut);font-size:12.5px;margin:2px 0 12px;max-width:880px}}
.b5{{margin:8px 0 0;padding-left:18px}}
.b5 li{{margin:3px 0;color:var(--fg)}}
.b5 code{{background:var(--card);padding:1px 5px;border-radius:4px}}
.charts{{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}}
.chart{{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:12px 14px}}
.ch-h{{font-weight:600;font-size:13px;margin-bottom:9px}}
.ch-row{{display:flex;align-items:center;gap:8px;margin:4px 0;font-size:12px}}
.ch-l{{min-width:120px;color:var(--mut);font-family:ui-monospace,monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.ch-bar{{flex:1;height:12px;background:#0d0f15;border-radius:6px;overflow:hidden;border:1px solid var(--bd)}}
.ch-bar i{{display:block;height:100%;background:linear-gradient(90deg,#3fb950,#58a6ff)}}
.ch-n{{min-width:74px;text-align:right;font-family:ui-monospace,monospace;color:var(--fg)}}
.ch-p{{color:var(--mut)}}
.controls{{position:sticky;top:0;background:var(--bg);padding:10px 0;display:flex;gap:10px;flex-wrap:wrap;z-index:5}}
select,input{{background:var(--card);color:var(--fg);border:1px solid var(--bd);border-radius:6px;padding:6px 10px}}
input#q{{min-width:240px}}
.count{{color:var(--mut);align-self:center;font-size:12px}}
.pcard{{background:var(--card);border:1px solid var(--bd);border-radius:9px;margin:0 0 8px}}
.pcard>summary{{cursor:pointer;padding:10px 13px;display:flex;align-items:center;gap:12px;list-style:none}}
.pcard>summary::-webkit-details-marker{{display:none}}
.pcard>summary:hover{{background:#1b2230}}
.pid{{font-family:ui-monospace,monospace;font-size:11px;color:var(--mut);min-width:96px}}
.pname{{font-weight:600;min-width:150px}}
.pmeta{{color:var(--mut);font-size:12px;min-width:200px}}
.ptags{{color:var(--ac);font-size:12px;font-family:ui-monospace,monospace;margin-left:auto}}
.pbody{{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:6px 16px 16px;border-top:1px solid var(--bd)}}
@media(max-width:760px){{.pbody{{grid-template-columns:1fr}}}}
.pcol h4{{margin:12px 0 6px;font-size:13px}}
.cdt{{width:100%;border-collapse:collapse;font-size:12.5px}}
.cdt td{{padding:4px 8px;border-top:1px solid var(--bd)}}
.cd-k{{color:var(--mut);width:46%;font-family:ui-monospace,monospace}}
.cd-v{{font-weight:500}}
.note{{color:var(--mut);font-size:12px;margin:4px 0 14px}}
</style></head><body><div class="wrap">
<h1>🎭 Persona database</h1>
<p class="sub">{total} simulated developer personas from <code>{db}</code> — each with a Big-Five personality and ~20 coding-preference dimensions. The charts below show the whole-DB distribution; the list lets you browse individuals.</p>

<h2>📊 Distribution across the database</h2>
{charts}

<h2>🔎 Browse personas</h2>
{capped}
<div class="controls">
  <input id="q" placeholder="search name / occupation / any preference…" oninput="flt()">
  <select id="ftrait" onchange="flt()"><option value="">▸ any trait</option>{trait_opts}</select>
  <select id="ftrust" onchange="flt()"><option value="">▸ any trust</option><option value="high">trust: high</option><option value="low">trust: low</option></select>
  <select id="flang" onchange="flt()"><option value="">▸ any language</option>{lang_opts}</select>
  <button onclick="rst()">clear</button>
  <span id="count" class="count"></span>
</div>
<div id="list">{cards}</div>

<script>
var CARDS=[].slice.call(document.querySelectorAll('.pcard'));
function flt(){{
  var q=document.getElementById('q').value.toLowerCase().trim();
  var tr=document.getElementById('ftrait').value, tu=document.getElementById('ftrust').value, lg=document.getElementById('flang').value;
  var shown=0;
  CARDS.forEach(function(c){{
    var ok=(!q||c.dataset.search.indexOf(q)>=0)&&(!tr||c.dataset.trait===tr)&&(!tu||c.dataset.trust===tu)&&(!lg||c.dataset.lang===lg);
    c.style.display=ok?'':'none'; if(ok)shown++;
  }});
  document.getElementById('count').textContent=shown+' / '+CARDS.length+' shown';
}}
function rst(){{['q','ftrait','ftrust','flang'].forEach(function(id){{document.getElementById(id).value='';}});flt();}}
flt();
</script>
</div></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--limit", type=int, default=500, help="max persona cards to render (charts use all)")
    args = ap.parse_args()
    db = Path(args.db)
    if not db.exists():
        print(f"persona DB not found: {db}")
        return 1
    personas = load(db)
    render(personas, Path(args.out).resolve(), db.name, args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

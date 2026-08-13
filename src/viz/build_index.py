#!/usr/bin/env python3
"""build_index.py — the single self-contained entry page for data/viz/.

Inlines the three standalone reports into ONE index.html with top tabs (no iframes,
no external files — everything lives in this one file so it opens anywhere). Each
sub-page is generated independently by its own builder, then its <style> + <body>
are extracted and embedded under a tab:
  • Eval runs    <- eval-runs.html   (build_report.py)
  • Task library <- cases.html       (build_cases.py)
  • Personas     <- personas.html    (build_personas.py)

Usage:
    python3 src/viz/build_index.py            # inline the existing sub-pages -> index.html
    python3 src/viz/build_index.py --build    # (re)build all three sub-pages first, then inline
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VIZ_DIR = REPO_ROOT / "data" / "viz"
if not VIZ_DIR.parent.exists():
    VIZ_DIR = Path(__file__).resolve().parents[3] / "UserSimulation" / "data" / "viz"
LIB = Path(__file__).resolve().parent

# order: PersonaSchema (reference) first, then Personas, the Task library, then the Eval results.
TABS = [
    ("schema.html", "tab-schema", "🧬 PersonaSchema", "The persona attribute schema: every dimension, its candidate values, scope, and meaning."),
    ("personas.html", "tab-personas", "🎭 Personas", "The developer-persona database: personality + coding-preference distributions."),
    ("cases.html", "tab-cases", "🗂️ Task library", "The 282-case taxonomy: 8 families / 27 sub-skills, real vs synthesized."),
    ("eval-runs.html", "tab-eval", "📊 Eval results", "Every harbor run — reward, persona, tokens, full chat trajectory."),
]


def extract(html_path: Path) -> tuple[str, str]:
    """Return (css, body_inner) from a generated sub-page.

    Each sub-page ships its own <script> that runs on load and defines globals like
    flt()/ALL/CARDS — three pages would collide and a single error would halt ALL
    later JS (including the tab switcher). So we wrap every sub-page <script> body in
    an IIFE: its identifiers become local, the pages can't clobber each other, and one
    page erroring can't break the others or the tabs.
    """
    txt = html_path.read_text(encoding="utf-8")
    css = ""
    m = re.search(r"<style>(.*?)</style>", txt, re.S)
    if m:
        css = m.group(1)
    mb = re.search(r"<body[^>]*>(.*)</body>", txt, re.S)
    body = mb.group(1) if mb else txt

    def _isolate(match):
        return "<script>try{(function(){\n" + match.group(1) + "\n})();}catch(e){console.error('subpage script error:',e);}</script>"
    body = re.sub(r"<script>(.*?)</script>", _isolate, body, flags=re.S)
    return css, body


def render(out: Path) -> None:
    sections = []
    css_blocks = []
    tab_btns = []
    for i, (src, tab_id, label, desc) in enumerate(TABS):
        path = out.parent / src
        if not path.exists():
            sections.append(f'<section id="{tab_id}" class="tabpane"><p class="missing">'
                            f'{label}: <code>{src}</code> not generated yet — run with --build.</p></section>')
            tab_btns.append(f'<button class="tab" data-tab="{tab_id}" data-desc="{desc}">{label}</button>')
            continue
        css, body = extract(path)
        # scope this page's CSS under its tab id so the three stylesheets don't collide.
        css_blocks.append(f"/* ===== {src} ===== */\n" + _scope_css(css, f"#{tab_id}"))
        # First pane is visible by DEFAULT (class on) so the page shows content even
        # before JS runs — a 10 MB page can be slow to execute JS, and an all-hidden
        # body would flash blank until then.
        on = " on" if i == 0 else ""
        on_btn = " on" if i == 0 else ""
        sections.append(f'<section id="{tab_id}" class="tabpane{on}">{body}</section>')
        tab_btns.append(f'<button class="tab{on_btn}" data-tab="{tab_id}" data-desc="{desc}">{label}</button>')

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.format(
        tabs="".join(tab_btns),
        subcss="\n".join(css_blocks),
        panes="".join(sections),
        first_id=TABS[0][1], first_desc=TABS[0][3],
    ), encoding="utf-8")
    kb = out.stat().st_size // 1024
    print(f"[index] single self-contained page ({kb:,} KB) -> {out}")
    print(f"open: file://{out.resolve()}")


def _scope_css(css: str, scope: str) -> str:
    """Prefix every selector in `css` with `scope` so it only applies inside that tab
    pane. Skips @-rules and :root. Best-effort (handles the flat stylesheets we emit)."""
    out_rules = []
    # split into rule blocks {selectors { body }}
    for block in re.findall(r"([^{}]+)\{([^{}]*)\}", css, re.S):
        sel, body = block[0].strip(), block[1].strip()
        if not sel:
            continue
        if sel.startswith("@") or sel.startswith("/*"):
            out_rules.append(f"{sel}{{{body}}}")
            continue
        scoped = []
        for one in sel.split(","):
            one = one.strip()
            if not one:
                continue
            if one in (":root", "html", "body", "*"):
                # map page-level selectors onto the tab pane itself
                scoped.append(scope if one in ("body", "html", ":root") else f"{scope} {one}")
            else:
                scoped.append(f"{scope} {one}")
        out_rules.append(f"{', '.join(scoped)}{{{body}}}")
    # keep @-rules (media/keyframes) that the regex above split oddly — re-add raw @media
    for at in re.findall(r"(@media[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\})", css, re.S):
        if at not in "\n".join(out_rules):
            out_rules.append(at)
    return "\n".join(out_rules)


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Persona × Copilot — eval workspace</title><style>
:root{{--bg:#0d1117;--bar:#161b22;--bd:#30363d;--fg:#e6edf3;--mut:#8b949e;--ac:#58a6ff}}
*{{box-sizing:border-box}}
html,body{{margin:0;background:var(--bg);color:var(--fg);font:14px -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}}
.top{{position:sticky;top:0;z-index:1000;background:var(--bar);border-bottom:1px solid var(--bd);padding:10px 18px;display:flex;align-items:center;gap:16px;flex-wrap:wrap}}
.brand{{font-weight:700;font-size:15px}}
.brand .mut{{color:var(--mut);font-weight:400;font-size:12px;margin-left:8px}}
.tabs{{display:flex;gap:6px;margin-left:8px}}
.tab{{background:transparent;color:var(--mut);border:1px solid transparent;border-radius:8px;padding:7px 14px;cursor:pointer;font-size:13.5px;font-weight:600}}
.tab:hover{{background:#1b2230;color:var(--fg)}}
.tab.on{{background:#1f6feb22;color:var(--ac);border-color:#1f6feb55}}
.desc{{color:var(--mut);font-size:12px;margin-left:auto}}
.tabpane{{display:none}}
.tabpane.on{{display:block}}
.missing{{color:var(--mut);padding:40px;text-align:center}}
/* sub-page styles, each scoped to its tab pane */
{subcss}
</style></head><body>
<div class="top">
  <div class="brand">🧪 Persona × Copilot <span class="mut">eval workspace</span></div>
  <div class="tabs">{tabs}</div>
  <span class="desc" id="desc">{first_desc}</span>
</div>
{panes}
<script>
var TABS=[].slice.call(document.querySelectorAll('.tab'));
function show(id,desc){{
  document.querySelectorAll('.tabpane').forEach(function(p){{p.classList.toggle('on',p.id===id);}});
  TABS.forEach(function(b){{b.classList.toggle('on',b.dataset.tab===id);}});
  if(desc)document.getElementById('desc').textContent=desc;
  location.hash=id;
}}
TABS.forEach(function(b){{b.onclick=function(){{show(b.dataset.tab,b.dataset.desc);}};}});
(function(){{
  var h=location.hash.replace('#','');
  var b=TABS.find(function(x){{return x.dataset.tab===h;}});
  if(b){{show(b.dataset.tab,b.dataset.desc);}}else{{show('{first_id}','{first_desc}');}}
}})();
</script>
</body></html>"""


def build_all() -> None:
    for mod in ("build_report", "build_cases", "build_personas", "build_schema"):
        print(f"--- {mod} ---")
        subprocess.run([sys.executable, str(LIB / f"{mod}.py")], check=False)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(VIZ_DIR / "index.html"))
    ap.add_argument("--build", action="store_true", help="rebuild all three sub-pages first")
    args = ap.parse_args()
    if args.build:
        build_all()
    render(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""dashboard.py — one good-looking overview of EVERY run under data/jobs/.

viz_case.py renders ONE case. This renders the whole corpus: it walks data/jobs/, reads each
trial's result.json (reward + per-dimension satisfaction questionnaire + agent/model/task/timing/
tokens), and writes a single self-contained data/dashboard.html — summary cards, a reward
histogram, and a sortable/filterable table where each row links into that case's existing
case-viz.html when one exists.

No dependencies, no server: open the file. Re-run after any batch to refresh.

Usage:
    python3 src/harbor/dashboard.py                 # scan data/jobs -> data/dashboard.html
    python3 src/harbor/dashboard.py --open          # also print a file:// link
    python3 src/harbor/dashboard.py --jobs-dir <d> --out <f.html>
"""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_JOBS = REPO_ROOT / "data" / "jobs"
DEFAULT_OUT = REPO_ROOT / "data" / "viz" / "dashboard.html"


def _g(d: dict, *path, default=None):
    cur = d
    for k in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k)
    return cur if cur is not None else default


def collect(jobs_dir: Path) -> list[dict]:
    """One row per trial across all jobs."""
    rows: list[dict] = []
    for job in sorted(jobs_dir.glob("*"), key=lambda p: p.name):
        if not job.is_dir():
            continue
        kind = "GUI" if job.name.startswith("gui-") else "CLI"
        case_viz = job / "case-viz.html"
        has_job_viz = case_viz.is_file()
        for rj in sorted(job.glob("*/result.json")):
            try:
                d = json.loads(rj.read_text())
            except Exception:
                continue
            trial = rj.parent
            reward = _g(d, "verifier_result", "rewards", "reward")
            q = _g(d, "verifier_result", "questionnaire", default={}) or {}
            dims = {}
            if isinstance(q, dict):
                for k, cell in q.items():
                    dims[k] = cell.get("score") if isinstance(cell, dict) else cell
            # prefer a per-trial viz if present, else the job-level one
            trial_viz = next(iter(trial.glob("*viz*.html")), None)
            viz = trial_viz or (case_viz if has_job_viz else None)
            rows.append({
                "job": job.name,
                "kind": kind,
                "trial": trial.name,
                "task": _g(d, "task_name", default=trial.name),
                "source": _g(d, "source", default=""),
                "agent": _g(d, "agent_info", "name", default=_g(d, "config", "agent", "name", default="")),
                "model": _g(d, "config", "agent", "model_name", default=""),
                "reward": reward,
                "dims": dims,
                "in_tok": _g(d, "agent_result", "n_input_tokens"),
                "out_tok": _g(d, "agent_result", "n_output_tokens"),
                "started": _g(d, "started_at", default=""),
                "viz": viz.resolve() if viz else None,  # absolute; made relative to --out at render time
            })
    return rows


def _reward_color(r) -> str:
    if r is None:
        return "#6b7280"
    if r >= 0.75:
        return "#16a34a"
    if r >= 0.5:
        return "#65a30d"
    if r >= 0.25:
        return "#d97706"
    return "#dc2626"


def render(rows: list[dict]) -> str:
    graded = [r for r in rows if isinstance(r["reward"], (int, float))]
    n_jobs = len({r["job"] for r in rows})
    avg = sum(r["reward"] for r in graded) / len(graded) if graded else 0
    n_cli = len([r for r in rows if r["kind"] == "CLI"])
    n_gui = len([r for r in rows if r["kind"] == "GUI"])

    # reward histogram (10 buckets)
    buckets = [0] * 10
    for r in graded:
        b = min(9, int(r["reward"] * 10))
        buckets[b] += 1
    bmax = max(buckets) or 1
    bars = "".join(
        f'<div class="bar" title="{i/10:.1f}–{(i+1)/10:.1f}: {c}">'
        f'<div class="fill" style="height:{c/bmax*100:.0f}%;background:{_reward_color((i+0.5)/10)}"></div>'
        f'<span>{c or ""}</span></div>'
        for i, c in enumerate(buckets)
    )

    # all questionnaire dimensions seen
    all_dims: list[str] = []
    for r in rows:
        for k in r["dims"]:
            if k not in all_dims:
                all_dims.append(k)

    def cell(r):
        viz = (f'<a href="{html.escape(r["viz"])}" target="_blank">viz ↗</a>' if r["viz"] else "·")
        rv = r["reward"]
        rtxt = f'{rv:.3f}' if isinstance(rv, (int, float)) else "—"
        rbadge = (f'<span class="reward" style="background:{_reward_color(rv)}">{rtxt}</span>')
        dimcells = "".join(
            f'<td class="dim">{("●"* (r["dims"].get(d) or 0)) if r["dims"].get(d) else "·"}'
            f'<i>{r["dims"].get(d) or ""}</i></td>'
            for d in all_dims
        )
        tok = ""
        if r["in_tok"] is not None:
            tok = f'{r["in_tok"]/1000:.0f}k→{(r["out_tok"] or 0)/1000:.1f}k'
        return (
            f'<tr data-kind="{r["kind"]}" data-reward="{rv if isinstance(rv,(int,float)) else -1}">'
            f'<td class="kind {r["kind"].lower()}">{r["kind"]}</td>'
            f'<td class="task" title="{html.escape(r["trial"])}">{html.escape(r["task"])}</td>'
            f'<td class="src">{html.escape(r["source"])}</td>'
            f'<td>{rbadge}</td>'
            f'{dimcells}'
            f'<td class="mut">{html.escape(r["model"] or r["agent"] or "")}</td>'
            f'<td class="mut">{tok}</td>'
            f'<td class="mut">{html.escape((r["started"] or "")[:19].replace("T"," "))}</td>'
            f'<td>{viz}</td>'
            f'</tr>'
        )

    dim_headers = "".join(f'<th class="dim">{html.escape(d)}</th>' for d in all_dims)
    body = "".join(cell(r) for r in rows)

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Harbor eval — data/ overview</title>
<style>
 :root{{--bg:#0b0f17;--panel:#141b2b;--line:#243049;--txt:#e6edf6;--mut:#8aa0c0;--accent:#5b9dff}}
 *{{box-sizing:border-box}}
 body{{margin:0;background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}}
 header{{padding:24px 28px 8px}}
 h1{{margin:0;font-size:20px;font-weight:650;letter-spacing:.2px}}
 .sub{{color:var(--mut);font-size:13px;margin-top:2px}}
 .cards{{display:flex;gap:14px;flex-wrap:wrap;padding:18px 28px}}
 .card{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 18px;min-width:120px}}
 .card .k{{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.6px}}
 .card .v{{font-size:26px;font-weight:700;margin-top:4px}}
 .hist{{display:flex;align-items:flex-end;gap:6px;height:90px;padding:10px 28px 4px}}
 .bar{{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%}}
 .bar .fill{{width:100%;border-radius:4px 4px 0 0;min-height:2px;transition:height .3s}}
 .bar span{{font-size:11px;color:var(--mut);margin-top:3px;height:14px}}
 .axis{{display:flex;justify-content:space-between;color:var(--mut);font-size:11px;padding:0 28px 10px}}
 .controls{{display:flex;gap:10px;align-items:center;padding:8px 28px;flex-wrap:wrap}}
 .controls input,.controls select{{background:var(--panel);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:7px 10px;font-size:13px}}
 .controls input{{min-width:220px}}
 .wrap{{padding:6px 20px 40px;overflow-x:auto}}
 table{{border-collapse:collapse;width:100%;font-size:13px}}
 th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}}
 th{{color:var(--mut);font-weight:600;cursor:pointer;user-select:none;position:sticky;top:0;background:var(--bg)}}
 th:hover{{color:var(--txt)}}
 td.task{{max-width:340px;overflow:hidden;text-overflow:ellipsis;font-weight:550}}
 td.mut,.src{{color:var(--mut)}}
 .reward{{display:inline-block;min-width:52px;text-align:center;color:#fff;border-radius:6px;padding:2px 8px;font-variant-numeric:tabular-nums;font-weight:650}}
 .kind{{font-size:11px;font-weight:700;border-radius:5px;padding:2px 7px}}
 .kind.cli{{background:#1e3a5f;color:#7cc4ff}} .kind.gui{{background:#42305f;color:#c79cff}}
 td.dim{{text-align:center;color:var(--accent)}} td.dim i{{color:var(--mut);font-style:normal;font-size:11px;margin-left:3px}}
 a{{color:var(--accent);text-decoration:none}} a:hover{{text-decoration:underline}}
 tr:hover td{{background:#0f1626}}
</style></head><body>
<header>
 <h1>Harbor eval — <span style="color:var(--accent)">data/</span> overview</h1>
 <div class="sub">every run under <code>data/jobs/</code> · satisfaction reward (0–1) = persona's "are you satisfied?"</div>
</header>
<div class="cards">
 <div class="card"><div class="k">jobs</div><div class="v">{n_jobs}</div></div>
 <div class="card"><div class="k">trials</div><div class="v">{len(rows)}</div></div>
 <div class="card"><div class="k">graded</div><div class="v">{len(graded)}</div></div>
 <div class="card"><div class="k">avg reward</div><div class="v" style="color:{_reward_color(avg)}">{avg:.3f}</div></div>
 <div class="card"><div class="k">CLI / GUI</div><div class="v">{n_cli}<span style="color:var(--mut);font-size:18px"> / {n_gui}</span></div></div>
</div>
<div class="hist">{bars}</div>
<div class="axis"><span>reward 0.0</span><span>distribution</span><span>1.0</span></div>
<div class="controls">
 <input id="q" placeholder="filter by task / model / source…" oninput="flt()">
 <select id="kind" onchange="flt()"><option value="">all (CLI+GUI)</option><option>CLI</option><option>GUI</option></select>
 <select id="rew" onchange="flt()"><option value="-1">any reward</option><option value="0.75">≥ 0.75</option><option value="0.5">≥ 0.5</option><option value="0.25">≥ 0.25</option><option value="0">graded only</option></select>
 <span class="sub" id="count"></span>
</div>
<div class="wrap"><table id="t">
<thead><tr>
 <th onclick="sortBy(0)">kind</th><th onclick="sortBy(1)">task</th><th onclick="sortBy(2)">source</th>
 <th onclick="sortBy(3)">reward</th>{dim_headers}
 <th>model</th><th>tokens</th><th onclick="sortBy(99)">started</th><th>viz</th>
</tr></thead>
<tbody>{body}</tbody>
</table></div>
<script>
 const tb=document.querySelector('#t tbody');
 function flt(){{
   const q=document.getElementById('q').value.toLowerCase();
   const k=document.getElementById('kind').value;
   const rm=parseFloat(document.getElementById('rew').value);
   let n=0;
   for(const tr of tb.rows){{
     const txt=tr.innerText.toLowerCase();
     const rv=parseFloat(tr.dataset.reward);
     let ok=(!q||txt.includes(q))&&(!k||tr.dataset.kind===k);
     if(ok&&rm>=0) ok = rv>=rm;     // graded-only(0) also drops ungraded(-1)
     tr.style.display=ok?'':'none'; if(ok)n++;
   }}
   document.getElementById('count').textContent=n+' shown';
 }}
 let asc={{}};
 function sortBy(i){{
   const rows=[...tb.rows]; asc[i]=!asc[i];
   rows.sort((a,b)=>{{
     let x,y;
     if(i===3){{x=parseFloat(a.dataset.reward);y=parseFloat(b.dataset.reward);}}
     else{{x=a.cells[i].innerText.toLowerCase();y=b.cells[i].innerText.toLowerCase();}}
     return (x>y?1:x<y?-1:0)*(asc[i]?1:-1);
   }});
   rows.forEach(r=>tb.appendChild(r));
 }}
 flt();
</script>
</body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description="render one overview HTML over all data/jobs runs")
    ap.add_argument("--jobs-dir", default=str(DEFAULT_JOBS))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--open", action="store_true", help="print a file:// link to open")
    args = ap.parse_args()

    jobs_dir = Path(args.jobs_dir).resolve()
    rows = collect(jobs_dir)
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    # Resolve each viz link relative to the dashboard's own location so file:// links
    # work no matter where --out points (e.g. data/viz/ linking into data/jobs/...).
    for r in rows:
        if r.get("viz"):
            r["viz"] = os.path.relpath(r["viz"], out.parent)
    out.write_text(render(rows))
    graded = sum(1 for r in rows if isinstance(r["reward"], (int, float)))
    print(f"[dashboard] {len(rows)} trials ({graded} graded) across "
          f"{len({r['job'] for r in rows})} jobs -> {out}")
    if args.open:
        print(f"  open: file://{out}")


if __name__ == "__main__":
    main()

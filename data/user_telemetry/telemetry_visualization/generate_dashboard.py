#!/usr/bin/env python3

import html
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
EXPORT_DIR = ROOT / "exports"
OUTPUT_PATH = Path(__file__).resolve().parent / "index.html"
TABLES = {
    "Restricted telemetry": "copilot_cli_v0_restricted_telemetry_20k_*.jsonl",
    "Main telemetry": "copilot_cli_v0_telemetry_20k_*.jsonl",
}
HISTORICAL_COUNTS = {
    "1 hour": 14_425_507,
    "3 days": 2_406_306_444,
}


def parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def five_minute_bucket(timestamp: datetime) -> str:
    bucket_minute = timestamp.minute - timestamp.minute % 5
    return timestamp.replace(minute=bucket_minute, second=0, microsecond=0).isoformat()


def collect_table(label: str, pattern: str) -> dict[str, Any]:
    matches = sorted(EXPORT_DIR.glob(pattern))
    if not matches:
        raise FileNotFoundError(f"No telemetry export matched {pattern}")

    source = matches[-1]
    kinds: Counter[str] = Counter()
    timeline: Counter[str] = Counter()
    field_presence: Counter[str] = Counter()
    metric_keys: Counter[str] = Counter()
    session_ids: set[str] = set()
    timestamps: list[datetime] = []
    rows = 0

    with source.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            rows += 1
            kinds[str(row.get("kind") or "unknown")] += 1

            timestamp = parse_datetime(row.get("timestamp"))
            if timestamp is not None:
                timestamps.append(timestamp)
                timeline[five_minute_bucket(timestamp)] += 1

            session_id = row.get("session_id")
            if session_id:
                session_ids.add(str(session_id))

            for field in ("properties", "metrics", "features", "client", "model_call_id"):
                if row.get(field):
                    field_presence[field] += 1

            metrics = row.get("metrics")
            if isinstance(metrics, dict):
                metric_keys.update(str(key) for key in metrics)

    return {
        "label": label,
        "source": source.name,
        "rows": rows,
        "bytes": source.stat().st_size,
        "kinds": kinds,
        "timeline": timeline,
        "field_presence": field_presence,
        "metric_keys": metric_keys,
        "unique_sessions": len(session_ids),
        "first_timestamp": min(timestamps).isoformat() if timestamps else None,
        "last_timestamp": max(timestamps).isoformat() if timestamps else None,
    }


def aggregate() -> dict[str, Any]:
    tables = [collect_table(label, pattern) for label, pattern in TABLES.items()]
    combined_kinds: Counter[str] = Counter()
    combined_timeline: dict[str, Counter[str]] = defaultdict(Counter)
    for table in tables:
        combined_kinds.update(table["kinds"])
        for bucket, count in table["timeline"].items():
            combined_timeline[bucket][table["label"]] = count

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tables": tables,
        "downloaded_rows": sum(table["rows"] for table in tables),
        "downloaded_bytes": sum(table["bytes"] for table in tables),
        "combined_kinds": combined_kinds,
        "timeline": combined_timeline,
    }


def compact_payload(stats: dict[str, Any]) -> dict[str, Any]:
    table_payload = []
    for table in stats["tables"]:
        table_payload.append(
            {
                "label": table["label"],
                "rows": table["rows"],
                "bytes": table["bytes"],
                "uniqueSessions": table["unique_sessions"],
                "firstTimestamp": table["first_timestamp"],
                "lastTimestamp": table["last_timestamp"],
                "kinds": table["kinds"].most_common(),
                "fieldPresence": dict(table["field_presence"]),
                "metricKeys": table["metric_keys"].most_common(8),
            }
        )

    return {
        "generatedAt": stats["generated_at"],
        "downloadedRows": stats["downloaded_rows"],
        "downloadedBytes": stats["downloaded_bytes"],
        "historicalCounts": HISTORICAL_COUNTS,
        "tables": table_payload,
        "combinedKinds": stats["combined_kinds"].most_common(14),
        "timeline": [
            {"bucket": bucket, **counts}
            for bucket, counts in sorted(stats["timeline"].items())
        ],
    }


def render(stats: dict[str, Any]) -> str:
    payload = json.dumps(compact_payload(stats), ensure_ascii=True).replace("</", "<\\/")
    source_names = " / ".join(html.escape(table["source"]) for table in stats["tables"])
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Copilot CLI Telemetry Overview</title>
  <style>
    :root {{
      --ink: #17201d; --muted: #66706c; --paper: #f4f1e8; --panel: #fffdf7;
      --line: #d9d4c7; --green: #146b52; --coral: #d85b3f; --gold: #d5a72e;
      --blue: #297da0; --shadow: 0 12px 30px rgba(31, 44, 38, .08);
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; color: var(--ink); background: var(--paper); font-family: Georgia, "Noto Serif SC", serif; }}
    body::before {{ content: ""; position: fixed; inset: 0; pointer-events: none; opacity: .32;
      background-image: radial-gradient(#b8b2a4 0.7px, transparent 0.7px); background-size: 14px 14px; }}
    main {{ position: relative; width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 46px 0 64px; }}
    header {{ display: grid; grid-template-columns: 1.5fr .7fr; gap: 36px; align-items: end; border-bottom: 2px solid var(--ink); padding-bottom: 24px; }}
    .eyebrow {{ margin: 0 0 10px; color: var(--green); font: 700 12px/1.2 ui-monospace, monospace; text-transform: uppercase; letter-spacing: 0; }}
    h1 {{ margin: 0; max-width: 760px; font-size: clamp(38px, 6vw, 74px); line-height: .98; font-weight: 500; letter-spacing: 0; }}
    .lede {{ margin: 18px 0 0; max-width: 700px; color: var(--muted); font-size: 17px; line-height: 1.65; }}
    .stamp {{ min-width: 0; color: var(--muted); font: 12px/1.65 ui-monospace, monospace; border-left: 1px solid var(--line); padding-left: 20px; overflow-wrap: anywhere; }}
    .stamp a {{ display:inline-block; margin-top:10px; padding:7px 9px; border:1px solid var(--green); border-radius:4px; color:var(--green); text-decoration:none; }}
    .cards {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 24px 0; }}
    .card, .panel {{ background: rgba(255,253,247,.94); border: 1px solid var(--line); border-radius: 6px; box-shadow: var(--shadow); }}
    .card {{ min-height: 142px; padding: 18px; display: flex; flex-direction: column; justify-content: space-between; }}
    .card strong {{ font: 500 clamp(25px, 3.2vw, 42px)/1 Georgia, serif; font-variant-numeric: tabular-nums; }}
    .label {{ color: var(--muted); font: 700 11px/1.4 ui-monospace, monospace; text-transform: uppercase; letter-spacing: 0; }}
    .card small {{ color: var(--muted); line-height: 1.35; }}
    .grid {{ display: grid; grid-template-columns: 1.45fr 1fr; gap: 14px; margin-top: 14px; }}
    .panel {{ padding: 22px; min-width: 0; }}
    .panel.wide {{ grid-column: 1 / -1; }}
    .panel-head {{ display: flex; align-items: baseline; justify-content: space-between; gap: 16px; margin-bottom: 18px; }}
    h2 {{ margin: 0; font-size: 22px; font-weight: 500; }}
    .hint {{ color: var(--muted); font: 11px/1.4 ui-monospace, monospace; text-align: right; }}
    .bars {{ display: grid; gap: 9px; }}
    .bar-row {{ display: grid; grid-template-columns: minmax(145px, 1.1fr) 3fr 72px; gap: 10px; align-items: center; font: 12px/1.2 ui-monospace, monospace; }}
    .bar-label {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .track {{ height: 11px; background: #e8e3d7; border-radius: 2px; overflow: hidden; }}
    .fill {{ height: 100%; background: var(--green); transform-origin: left; animation: grow .8s ease-out both; }}
    .bar-value {{ text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; }}
    @keyframes grow {{ from {{ transform: scaleX(0); }} }}
    #timeline {{ width: 100%; height: 250px; display: block; }}
    .legend {{ display: flex; gap: 18px; color: var(--muted); font: 11px/1 ui-monospace, monospace; }}
    .dot {{ display: inline-block; width: 9px; height: 9px; margin-right: 6px; border-radius: 50%; }}
    table {{ width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 14px; }}
    th, td {{ padding: 11px 8px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }}
    th {{ color: var(--muted); font: 700 10px/1.3 ui-monospace, monospace; text-transform: uppercase; }}
    td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .coverage {{ display: grid; gap: 14px; }}
    .coverage-group h3 {{ margin: 0 0 8px; font: 700 12px/1.3 ui-monospace, monospace; }}
    .chips {{ display: flex; flex-wrap: wrap; gap: 7px; }}
    .chip {{ padding: 6px 8px; border: 1px solid var(--line); border-radius: 4px; background: #f8f4ea; font: 11px/1 ui-monospace, monospace; }}
    footer {{ margin-top: 18px; padding: 18px 4px; color: var(--muted); font-size: 12px; line-height: 1.65; }}
    code {{ font-family: ui-monospace, monospace; }}
    @media (max-width: 820px) {{
      header, .grid {{ grid-template-columns: 1fr; }} .stamp {{ border-left: 0; padding-left: 0; }}
      .cards {{ grid-template-columns: repeat(2, 1fr); }} .panel.wide {{ grid-column: auto; }}
    }}
    @media (max-width: 520px) {{
      main {{ width: min(100% - 20px, 1180px); padding-top: 28px; }} .cards {{ grid-template-columns: 1fr; }}
      .panel {{ padding: 16px; overflow: hidden; }} .bar-row {{ grid-template-columns: minmax(0, 1.25fr) minmax(36px, 1fr) 52px; gap: 6px; }}
      th, td {{ padding: 9px 4px; overflow-wrap: anywhere; font-size: 11px; }} .hint {{ max-width: 95px; }}
    }}
  </style>
</head>
<body>
<main>
  <header>
    <div>
      <p class="eyebrow">Hydro / Copilot CLI / 2026-07-11 UTC</p>
      <h1>Telemetry at a glance</h1>
      <p class="lede">Two currently accessible CLI telemetry tables. This page summarizes historical query volume and the local 40K sample without exposing raw restricted content.</p>
    </div>
    <div class="stamp">SOURCE SNAPSHOT<br>{source_names}<br><br>STATIC · LOCAL · AGGREGATE ONLY<br><a href="/">Browse individual events →</a></div>
  </header>

  <section class="cards" id="cards"></section>
  <section class="grid">
    <article class="panel wide">
      <div class="panel-head"><h2>Events per 5 minutes</h2><div class="legend"><span><i class="dot" style="background:var(--coral)"></i>Restricted</span><span><i class="dot" style="background:var(--green)"></i>Main</span></div></div>
      <svg id="timeline" role="img" aria-label="Telemetry events over time"></svg>
    </article>
    <article class="panel">
      <div class="panel-head"><h2>Event kinds</h2><span class="hint">Both tables · Top 14</span></div>
      <div class="bars" id="kind-bars"></div>
    </article>
    <article class="panel">
      <div class="panel-head"><h2>Sample comparison</h2><span class="hint">Local download</span></div>
      <table><thead><tr><th>Table</th><th>Rows</th><th>Sessions</th><th>Size</th></tr></thead><tbody id="table-body"></tbody></table>
    </article>
    <article class="panel wide">
      <div class="panel-head"><h2>Field coverage and common metrics</h2><span class="hint">Field names and frequency only</span></div>
      <div class="coverage" id="coverage"></div>
    </article>
  </section>
  <footer>Count scope: historical totals come from the 2026-07-11 Kusto query. Charts use the downloaded 20,000 + 20,000 row sample from the latest one-hour window. Unique sessions are deduplicated independently per table and cannot be added across tables. Run <code>python3 generate_dashboard.py</code> to refresh this page from the latest exports.</footer>
</main>
<script>
const DATA = {payload};
const fmt = new Intl.NumberFormat('en-US');
const compact = new Intl.NumberFormat('en-US', {{notation:'compact', maximumFractionDigits:1}});
const bytes = n => n >= 1e9 ? (n/1e9).toFixed(1)+' GB' : (n/1e6).toFixed(1)+' MB';
const pct = (n, total) => (100*n/total).toFixed(1)+'%';

const cards = [
  ['Accessible in 1 hour', fmt.format(DATA.historicalCounts['1 hour']), 'Measured Kusto rows across both tables'],
  ['Accessible in 3 days', compact.format(DATA.historicalCounts['3 days']), fmt.format(DATA.historicalCounts['3 days'])+' rows'],
  ['Local sample', fmt.format(DATA.downloadedRows), '20,000 rows from each table'],
  ['Local size', bytes(DATA.downloadedBytes), 'Raw JSONL is not embedded in this page']
];
document.querySelector('#cards').innerHTML = cards.map(c => `<article class="card"><span class="label">${{c[0]}}</span><strong>${{c[1]}}</strong><small>${{c[2]}}</small></article>`).join('');

const maxKind = DATA.combinedKinds[0]?.[1] || 1;
document.querySelector('#kind-bars').innerHTML = DATA.combinedKinds.map(([name,count], i) => `<div class="bar-row"><span class="bar-label" title="${{name}}">${{name}}</span><span class="track"><span class="fill" style="width:${{100*count/maxKind}}%;animation-delay:${{i*35}}ms"></span></span><span class="bar-value">${{fmt.format(count)}}</span></div>`).join('');

document.querySelector('#table-body').innerHTML = DATA.tables.map(t => `<tr><td>${{t.label}}</td><td class="num">${{fmt.format(t.rows)}}</td><td class="num">${{fmt.format(t.uniqueSessions)}}</td><td class="num">${{bytes(t.bytes)}}</td></tr>`).join('');

document.querySelector('#coverage').innerHTML = DATA.tables.map(t => {{
  const fields = Object.entries(t.fieldPresence).map(([k,v]) => `<span class="chip">${{k}} · ${{pct(v,t.rows)}}</span>`).join('');
  const metrics = t.metricKeys.map(([k,v]) => `<span class="chip">${{k}} · ${{fmt.format(v)}}</span>`).join('');
  return `<div class="coverage-group"><h3>${{t.label}}</h3><div class="chips">${{fields}}</div><div class="chips" style="margin-top:7px">${{metrics}}</div></div>`;
}}).join('');

function drawTimeline() {{
  const svg = document.querySelector('#timeline');
  const width = Math.max(640, svg.clientWidth || 640), height = 250, pad = {{l:42,r:14,t:12,b:30}};
  svg.setAttribute('viewBox', `0 0 ${{width}} ${{height}}`);
  const labels = DATA.tables.map(t => t.label), colors = ['#d85b3f','#146b52'];
  const values = DATA.timeline.flatMap(d => labels.map(label => d[label] || 0));
  const max = Math.max(...values, 1), x = i => pad.l + i*(width-pad.l-pad.r)/Math.max(DATA.timeline.length-1,1), y = v => height-pad.b-v*(height-pad.t-pad.b)/max;
  let markup = '';
  for (let i=0;i<=4;i++) {{ const value=max*i/4, yy=y(value); markup += `<line x1="${{pad.l}}" y1="${{yy}}" x2="${{width-pad.r}}" y2="${{yy}}" stroke="#d9d4c7"/><text x="${{pad.l-7}}" y="${{yy+4}}" text-anchor="end" fill="#66706c" font-size="10" font-family="monospace">${{compact.format(value)}}</text>`; }}
  labels.forEach((label, index) => {{ const points=DATA.timeline.map((d,i)=>`${{x(i)}},${{y(d[label]||0)}}`).join(' '); markup += `<polyline points="${{points}}" fill="none" stroke="${{colors[index]}}" stroke-width="2.5" stroke-linejoin="round"/>`; }});
  [0, Math.floor((DATA.timeline.length-1)/2), DATA.timeline.length-1].forEach(i => {{ if(i<0) return; const d=new Date(DATA.timeline[i].bucket); markup += `<text x="${{x(i)}}" y="${{height-8}}" text-anchor="${{i===0?'start':i===DATA.timeline.length-1?'end':'middle'}}" fill="#66706c" font-size="10" font-family="monospace">${{d.toISOString().slice(11,16)}} UTC</text>`; }});
  svg.innerHTML = markup;
}}
drawTimeline(); window.addEventListener('resize', drawTimeline);
</script>
</body>
</html>
"""


def main() -> None:
    stats = aggregate()
    OUTPUT_PATH.write_text(render(stats), encoding="utf-8")
    print(f"Wrote aggregate-only dashboard to {OUTPUT_PATH}")
    print(f"Processed {stats['downloaded_rows']:,} rows from {len(stats['tables'])} tables")


if __name__ == "__main__":
    main()
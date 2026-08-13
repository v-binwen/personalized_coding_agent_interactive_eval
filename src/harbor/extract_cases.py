#!/usr/bin/env python3
"""Turn a Harbor persona job into readable CASE.txt files.

For each trial in a job, the persona (claude-code) transcript lives in a noisy
stream-json file, and the Copilot CLI side it drove is buried in a
tool-results/<hash>.txt blob. This script stitches both sides into one readable
CASE.txt per trial, so you don't have to dig.

Usage:
    python src/harbor/extract_cases.py                 # newest job under data/jobs
    python src/harbor/extract_cases.py <job-dir>       # a specific job dir
"""
import glob
import json
import sys
from pathlib import Path

JOBS_DIR = Path(__file__).parent / "jobs"


def latest_job() -> Path:
    jobs = sorted(JOBS_DIR.glob("persona-*"), key=lambda p: p.name)
    if not jobs:
        sys.exit(f"no jobs found under {JOBS_DIR}")
    return jobs[-1]


def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    for p in content if isinstance(content, list) else []:
        if not isinstance(p, dict):
            continue
        t = p.get("type")
        if t == "text":
            parts.append(p.get("text", ""))
        elif t == "tool_use":
            parts.append(f"[TOOL {p.get('name')}] " + json.dumps(p.get("input", {}))[:1500])
        elif t == "tool_result":
            c = p.get("content", "")
            if isinstance(c, list):
                c = "".join(x.get("text", "") for x in c if isinstance(x, dict))
            parts.append("[TOOL RESULT]\n" + str(c)[:2500])
    return "\n".join(parts)


def persona_side(trial: Path) -> list[str]:
    """The claude-code (persona) transcript, from its session jsonl."""
    jsonls = glob.glob(str(trial / "agent/sessions/projects/*/[!.]*.jsonl"))
    if not jsonls:
        return ["(no persona session jsonl found)"]
    out = []
    for e in (json.loads(l) for l in open(jsonls[0]) if l.strip()):
        if e.get("type") in ("user", "assistant"):
            msg = e.get("message", {})
            body = text_of(msg.get("content", "")).strip()
            if body:
                out.append(f"\n----- {msg.get('role', e['type']).upper()} -----")
                out.append(body)
    return out


def copilot_side(trial: Path) -> list[str]:
    """The Copilot CLI agent trajectory it was driven through (the big blob)."""
    blobs = glob.glob(str(trial / "agent/sessions/projects/*/tool-results/*.txt"))
    out = []
    for blob in blobs:
        ev = [json.loads(l) for l in open(blob) if l.strip()]
        if not any(e.get("type") == "user.message" for e in ev):
            continue  # not a copilot trajectory
        out.append("\n" + "#" * 72)
        out.append("# Copilot CLI side (driven by the persona's `copilot -p` call)")
        out.append("#" * 72)
        for e in ev:
            t, d = e.get("type"), e.get("data", {})
            if t == "user.message":
                out.append("\n[persona -> Copilot]\n" + str(d.get("content") or d.get("text", "")))
            elif t == "assistant.reasoning":
                txt = d.get("text") or d.get("content", "")
                if txt:
                    out.append("\n[Copilot reasoning]\n" + str(txt)[:600])
            elif t == "assistant.message":
                txt = d.get("text") or d.get("content", "")
                if isinstance(txt, list):
                    txt = "".join(x.get("text", "") for x in txt if isinstance(x, dict))
                if str(txt).strip():
                    out.append("\n[Copilot]\n" + str(txt).strip()[:800])
            elif t == "tool.execution_start":
                out.append(f"\n[Copilot tool: {d.get('name')}] " + json.dumps(d.get("input", {}), ensure_ascii=False)[:500])
            elif t == "result":
                out.append("\n[Copilot result] " + json.dumps(d, ensure_ascii=False)[:400])
    return out


def main():
    job = Path(sys.argv[1]) if len(sys.argv) > 1 else latest_job()
    trials = [p for p in job.iterdir() if p.is_dir() and (p / "result.json").exists()]
    if not trials:
        sys.exit(f"no trials under {job}")
    print(f"job: {job}")
    for trial in sorted(trials):
        res = json.loads((trial / "result.json").read_text())
        name = res.get("task_name", trial.name)
        reward = (res.get("verifier_result") or {}).get("rewards", {})
        lines = [
            "=" * 72,
            f"CASE: {name}",
            f"reward: {reward}",
            "=" * 72,
        ]
        lines += persona_side(trial)
        lines += copilot_side(trial)
        out_path = trial / "CASE.txt"
        out_path.write_text("\n".join(lines))
        print(f"  {name:42} reward={reward}  -> {out_path}")


if __name__ == "__main__":
    main()

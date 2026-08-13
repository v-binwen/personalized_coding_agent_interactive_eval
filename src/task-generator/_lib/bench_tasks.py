#!/usr/bin/env python3
"""bench_tasks.py — a META-EVALUATION of the GENERATED tasks themselves.

Not "is Copilot good?" (that's eval.py) but "are the tasks gen-skill produced any GOOD?".
A good task is a STRAIGHT RULER: its reward reflects the agent's real skill. So we judge a
task by properties IT controls, cheapest-first:

  ① VALID    — Harbor-legal: instruction.md + task.toml + environment/ + tests/test.sh (exact)
               + a parseable rubric.json + the {{PERSONA}} placeholder still present.
               (static, free; fails here => Harbor would silently skip the case.)
  ② BUILDS   — environment/ actually `docker build`s (=> not a code dump / empty shell).
  ③ ANSWERABLE — an LLM judge reads ONLY instruction + environment (NOT any agent answer) and
               rates whether the task is well-posed: does a concrete answer exist in the env,
               and can the rubric dimensions actually be judged? A task that isn't answerable
               can never produce a meaningful reward, no matter how good the agent is.

These three need NO Copilot run, so they're the default full-sweep gates. The pricier signals
(discrimination across easy/hard, stability across repeats, weak-agent floor) come from the
self-evolve loop in gen-skill.md (run_skill_tasks.py + eval.py per round) — out of scope here.

Usage:
  bench_tasks.py                      # ①②③ over every case under task/
  bench_tasks.py --only C5 git        # only cases whose path matches any of these substrings
  bench_tasks.py --gates 1            # ① only (static, instant, no docker, no CAPI)
  bench_tasks.py --gates 12           # ①② (static + docker build), no CAPI
  bench_tasks.py --no-docker          # skip ② (handy on a box without docker)
  bench_tasks.py --report out.md      # also write a markdown report
  bench_tasks.py --model claude-haiku-4-5   # judge model for ③

Exit code = number of cases that FAILED any requested gate (0 = all clean).
"""
from __future__ import annotations
import argparse, json, subprocess, sys, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]              # .../UserSimulation
TASK_ROOT = REPO_ROOT / "task"

# ---- discover cases ---------------------------------------------------------
def find_cases(filters: list[str]) -> list[Path]:
    """Every leaf case dir (one holding instruction.md), excluding _archive."""
    cases = []
    for inst in TASK_ROOT.rglob("instruction.md"):
        if "_archive" in inst.parts:
            continue
        d = inst.parent
        rel = str(d.relative_to(REPO_ROOT))
        if filters and not any(f in rel for f in filters):
            continue
        cases.append(d)
    return sorted(cases)

# ---- ① VALID (static) -------------------------------------------------------
REQUIRED = ["instruction.md", "task.toml", "environment", "tests/test.sh"]

def gate_valid(case: Path) -> tuple[bool, str]:
    missing = [f for f in REQUIRED if not (case / f).exists()]
    if missing:
        return False, "missing " + ",".join(missing)
    # rubric.json must exist somewhere sensible and parse to a non-empty list of {key,question}
    rub = None
    for cand in (case / "environment" / "rubric.json", case / "rubric.json"):
        if cand.exists():
            rub = cand; break
    if rub is None:
        return False, "no rubric.json"
    try:
        data = json.loads(rub.read_text())
        if not (isinstance(data, list) and data and
                all(isinstance(q, dict) and "key" in q and "question" in q for q in data)):
            return False, "rubric.json malformed (need non-empty [{key,question}])"
    except Exception as e:
        return False, f"rubric.json unparseable: {e}"
    # {{PERSONA}} placeholder must survive AND be EXACTLY two braces. A malformed marker like
    # {{{{PERSONA}}}} contains the "{{PERSONA}}" substring (so a naive check passes) but
    # inject_persona.py won't match it — the persona silently never gets injected.
    inst = (case / "instruction.md").read_text()
    if not re.search(r"(?<!\{)\{\{PERSONA\}\}(?!\})", inst):
        if "PERSONA" in inst:
            return False, "malformed persona marker (not exactly {{PERSONA}} — won't inject)"
        return False, "instruction.md lost {{PERSONA}} placeholder"
    return True, f"{len(data)} rubric dims"

# ---- ② BUILDS (docker) ------------------------------------------------------
def gate_builds(case: Path) -> tuple[bool, str]:
    env = case / "environment"
    if not (env / "Dockerfile").exists():
        return False, "no Dockerfile"
    tag = "bench-" + re.sub(r"[^a-z0-9]+", "-", str(case.relative_to(TASK_ROOT)).lower())[:60]
    try:
        p = subprocess.run(["docker", "build", "-q", "-t", tag, "."],
                           cwd=env, capture_output=True, text=True, timeout=600)
    except FileNotFoundError:
        return False, "docker not installed (use --no-docker)"
    except subprocess.TimeoutExpired:
        return False, "docker build timed out (>600s)"
    if p.returncode != 0:
        tail = (p.stderr or p.stdout).strip().splitlines()[-1:] or [""]
        return False, "docker build failed: " + tail[0][:120]
    return True, "image builds"

# ---- ③ ANSWERABLE (LLM judge, no agent answer) -----------------------------
JUDGE_SYS = (
    "You audit whether a CODING-AGENT TASK is WELL-POSED. You are NOT solving it and you are NOT "
    "judging any agent — only whether the task itself is sound. A well-posed task has a concrete, "
    "locatable answer IN the provided environment, and a rubric whose dimensions can actually be "
    "judged from that environment. Reply ONLY with JSON: "
    '{"ratings":{"answer_exists":{"score":1-5,"reason":"..."},'
    '"locatable":{"score":1-5,"reason":"..."},'
    '"rubric_judgeable":{"score":1-5,"reason":"..."}}}. '
    "answer_exists: is there a determinate correct answer/outcome in this env? "
    "locatable: could a competent dev find it from what's given (not guesswork)? "
    "rubric_judgeable: do the rubric questions map to something checkable here?"
)

def _env_digest(case: Path, budget: int = 7000) -> str:
    """A compact view of the environment for the judge. CRUCIAL: much of the env's answer-bearing
    state (git history, installed deps, seeded files) is materialized at docker-BUILD time, not
    present as static files — so we ALSO show the Dockerfile, which describes what the env becomes
    (e.g. a `RUN git commit` chain proves the commit history the task refers to will exist)."""
    env = case / "environment"
    lines = ["FILE TREE (environment/):"]
    for p in sorted(env.rglob("*")):
        rel = p.relative_to(env)
        if "repo" in rel.parts and len(rel.parts) > 2:   # don't dump a whole repo snapshot
            continue
        lines.append(("  " * (len(rel.parts) - 1)) + rel.parts[-1] + ("/" if p.is_dir() else ""))
    out = "\n".join(lines)
    # the Dockerfile reveals build-time env state (history/deps/seed) the file tree can't show
    df = env / "Dockerfile"
    if df.exists():
        out += "\n\n--- Dockerfile (shows what the env becomes at build time) ---\n" + df.read_text()[:2000]
    # Inline the small answer-bearing artifacts by CONTENT (not a filename whitelist): logs, specs,
    # seed data, sample source. Without this the judge sees a filename but not the determinate
    # answer it implies, and wrongly rates the task "not locatable". Skip the big repo snapshot.
    ANSWER_EXT = {".txt", ".json", ".log", ".md", ".csv", ".yaml", ".yml", ".ini", ".cfg", ".py"}
    shown = 0
    for p in sorted(env.rglob("*")):
        if not p.is_file() or p.name == "Dockerfile":
            continue
        rel = p.relative_to(env)
        if "repo" in rel.parts:                 # never dump a whole vendored repo
            continue
        if p.suffix.lower() not in ANSWER_EXT:
            continue
        try:
            if p.stat().st_size > 4000:         # only SMALL, hand-authored artifacts
                continue
            body = p.read_text(errors="replace")
        except Exception:
            continue
        out += f"\n\n--- {rel} ---\n" + body[:1500]
        shown += 1
        if shown >= 12 or len(out) > budget:
            break
    return out[:budget]


def _extract_json(text: str) -> dict | None:
    """Pull the first balanced {...} object out of a model reply (handles nested braces)."""
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{": depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except Exception:
                    return None
    return None

def _llm_score(system: str, user: str, model: str, tries: int = 2):
    """Call the CAPI judge and parse a {ratings:{dim:{score}}} reply into {dim:int}.
    Returns (scores|None, note). scores is None ONLY when the JUDGE itself failed (call error,
    no JSON, empty) — that's bench infra flakiness, NOT a task defect, so callers must not bucket
    it as a task failure. A populated dict means the judge rated the task; the caller thresholds it."""
    sys.path.insert(0, str(REPO_ROOT))
    import requests
    from src.config import CAPI_BASE_URL, copilot_token
    last = "?"
    for _ in range(tries):
        try:
            r = requests.post(f"{CAPI_BASE_URL}/v1/messages",
                              headers={"Authorization": f"Bearer {copilot_token()}",
                                       "anthropic-version": "2023-06-01", "content-type": "application/json"},
                              json={"model": model, "max_tokens": 700, "system": system,
                                    "messages": [{"role": "user", "content": user}]}, timeout=90)
            r.raise_for_status()
            text = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        except Exception as e:
            last = f"call failed: {e}"; continue
        obj = _extract_json(text)
        if obj is None:
            last = "no JSON in reply"; continue
        ratings = obj.get("ratings", {})
        scores = {}
        for k, val in ratings.items():
            sc = val.get("score") if isinstance(val, dict) else val
            try: scores[k] = max(1, min(5, int(round(float(sc)))))
            except Exception: pass
        if scores:
            return scores, "; ".join(f"{k}={s}" for k, s in scores.items())
        last = "empty ratings"
    return None, f"JUDGE_ERR ({last})"

def gate_answerable(case: Path, model: str):
    """③ Returns (True/False/None, note). None = judge errored (not the task's fault)."""
    rub = next((c for c in (case/"environment"/"rubric.json", case/"rubric.json") if c.exists()), None)
    rubric_txt = rub.read_text()[:1200] if rub else "(none)"
    instruction = (case / "instruction.md").read_text()[:2500]
    user = (f"TASK INSTRUCTION (persona placeholder is fine):\n{instruction}\n\n"
            f"ENVIRONMENT:\n{_env_digest(case)}\n\nRUBRIC:\n{rubric_txt}")
    scores, note = _llm_score(JUDGE_SYS, user, model)
    if scores is None:
        return None, note
    avg = sum(scores.values()) / len(scores)
    ok = avg >= 3.5 and min(scores.values()) > 2   # well-posed: good mean, no hard-fail dim
    return ok, f"{note} (avg {avg:.1f})"

# ---- ④ VERIFIER self-check (static) ----------------------------------------
# These tasks are satisfaction-graded: tests/test.sh is a COLLECTOR that must (a) run without a
# syntax error and (b) write /logs/verifier/reward.txt, else the eval pipeline gets no signal.
# We can't run it outside the container, but we can statically assert the contract holds.
def gate_verifier(case: Path) -> tuple[bool, str]:
    sh = case / "tests" / "test.sh"
    if not sh.exists():
        return False, "no tests/test.sh"
    txt = sh.read_text()
    if "reward.txt" not in txt:
        return False, "test.sh never writes reward.txt (eval gets no signal)"
    # bash -n: catch syntax errors in the collector without executing it
    p = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True)
    if p.returncode != 0:
        return False, "test.sh syntax error: " + (p.stderr.strip().splitlines()[-1:] or [""])[0][:100]
    return True, "collector writes reward, syntax ok"

# ---- ⑤ COVERAGE consistency (static, coverage-graded tasks only) ------------
# For write-tests tasks the coverage target lives in 3 places that must agree: task.toml's
# TARGET_COVERAGE, a `coverage` rubric dimension, and a coverage tool in the Dockerfile.
def is_coverage_task(case: Path) -> bool:
    return "TARGET_COVERAGE" in (case / "task.toml").read_text() or \
           "write-unit-tests" in str(case)

def gate_coverage(case: Path) -> tuple[bool, str]:
    toml = (case / "task.toml").read_text()
    m = re.search(r"TARGET_COVERAGE\s*=\s*\"?(\d+)", toml)
    if not m:
        return False, "coverage task but no TARGET_COVERAGE in task.toml"
    target = int(m.group(1))
    rub = next((c for c in (case/"environment"/"rubric.json", case/"rubric.json") if c.exists()), None)
    has_cov_dim = rub and "coverage" in rub.read_text().lower()
    df = case / "environment" / "Dockerfile"
    has_cov_tool = df.exists() and re.search(r"pytest-cov|coverage", df.read_text())
    miss = []
    if not has_cov_dim:  miss.append("rubric has no coverage dim")
    if not has_cov_tool: miss.append("Dockerfile installs no coverage tool")
    if miss:
        return False, f"target={target}% but " + "; ".join(miss)
    return True, f"target={target}%, rubric+tooling consistent"

# ---- ③ SOLUTION presence (warning, not a hard fail) -------------------------
# An empty solution/ means there's no oracle to objectively verify the task has a reachable
# answer — the judge falls back to ⑥/⑦. We surface it as a soft warning, not a failure.
def check_solution(case: Path) -> tuple[bool, str]:
    sol = case / "solution"
    if not sol.exists():
        return True, "(no solution/ dir — satisfaction-graded)"
    files = [f for f in sol.rglob("*") if f.is_file()]
    if not files:
        return False, "solution/ exists but is EMPTY (no oracle to verify reachability)"
    return True, f"solution/ has {len(files)} file(s)"

# ---- ⑦ RUBRIC quality (LLM judge) ------------------------------------------
RUBRIC_SYS = (
    "You audit a TASK'S RUBRIC (the questionnaire a simulated user fills after an agent attempts "
    "the task). Judge ONLY the rubric's fitness for THIS task class. Reply ONLY JSON: "
    '{"ratings":{"fit":{"score":1-5,"reason":"..."},'
    '"discriminating":{"score":1-5,"reason":"..."},'
    '"non_generic":{"score":1-5,"reason":"..."}}}. '
    "fit: do the dimensions capture what a user of THIS kind of task actually cares about? "
    "discriminating: would a great vs a poor agent answer score differently, or would everything "
    "trivially get 5/5? non_generic: is it tailored, not a copy-paste generic resolution/trust set?"
)

def gate_rubric(case: Path, model: str):
    """⑦ Returns (True/False/None, note). None = judge errored (not the task's fault)."""
    rub = next((c for c in (case/"environment"/"rubric.json", case/"rubric.json") if c.exists()), None)
    if not rub:
        return False, "no rubric.json"
    task_desc = (case / "instruction.md").read_text()[:1500]
    user = f"TASK CLASS (from instruction):\n{task_desc}\n\nITS RUBRIC:\n{rub.read_text()[:1500]}"
    scores, note = _llm_score(RUBRIC_SYS, user, model)
    if scores is None:
        return None, note
    avg = sum(scores.values()) / len(scores)
    return (avg >= 3.5 and min(scores.values()) > 2), f"{note} (avg {avg:.1f})"

# ---- verdict bucket ---------------------------------------------------------
def bucket(v: dict) -> str:
    if v.get("valid") is False:      return "INVALID"       # would be skipped by Harbor
    if v.get("builds") is False:     return "EMPTY_SHELL"   # env won't come up
    if v.get("verifier") is False:   return "DEAD_VERIFIER" # judge pipeline gets no reward
    if v.get("coverage") is False:   return "COV_INCONSIST" # coverage target not wired through
    if v.get("answerable") is False: return "ILL_POSED"     # no determinate answer in env
    if v.get("rubric") is False:     return "WEAK_RUBRIC"   # questionnaire won't discriminate
    return "OK"

# ---- main -------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="meta-eval: are the generated tasks any good?")
    ap.add_argument("--only", nargs="*", default=[], help="path substrings to filter cases")
    ap.add_argument("--gates", default="12457",
                    help="gates to run: 1=valid 2=builds 3=answerable(LLM) 4=verifier "
                         "5=coverage 7=rubric(LLM). e.g. 1 / 12 / 12457 / 1457(no docker)")
    ap.add_argument("--no-docker", action="store_true", help="skip gate ② (docker build)")
    ap.add_argument("--no-llm", action="store_true", help="skip LLM gates ③⑦ (free, offline)")
    ap.add_argument("--model", default="claude-haiku-4-5", help="judge model for LLM gates ③⑦")
    ap.add_argument("--report", default=None, help="write a markdown report to this path")
    args = ap.parse_args()

    g = set(args.gates)
    run1 = "1" in g
    run2 = "2" in g and not args.no_docker
    run3 = "3" in g and not args.no_llm
    run4 = "4" in g
    run5 = "5" in g
    run7 = "7" in g and not args.no_llm
    enabled = "".join(d for d, on in
                      [("①", run1), ("②", run2), ("③", run3), ("④", run4), ("⑤", run5), ("⑦", run7)] if on)

    cases = find_cases(args.only)
    if not cases:
        sys.exit("no cases found under task/ (check --only)")
    print(f"benching {len(cases)} cases  gates={enabled}\n")

    # ordered hard gates: (flag, key, fn, label) — first failure buckets the case and stops it.
    HARD = [
        (run1, "valid",      lambda c: gate_valid(c),             "INVALID"),
        (run2, "builds",     lambda c: gate_builds(c),            "EMPTY_SHELL"),
        (run4, "verifier",   lambda c: gate_verifier(c),          "DEAD_VERIFIER"),
        (run5, "coverage",   lambda c: gate_coverage(c),          "COV_INCONSIST"),  # cov tasks only
        (run3, "answerable", lambda c: gate_answerable(c, args.model), "ILL_POSED"),
        (run7, "rubric",     lambda c: gate_rubric(c, args.model),     "WEAK_RUBRIC"),
    ]

    rows, failed, judge_errs = [], 0, 0
    for case in cases:
        rel = str(case.relative_to(TASK_ROOT))
        v: dict = {}
        # solution presence is always a soft warning, never a hard fail
        sol_ok, sol_why = check_solution(case)
        v["solution_why"] = sol_why
        stopped = False
        for flag, key, fn, label in HARD:
            if not flag:
                continue
            if key == "coverage" and not is_coverage_task(case):
                v["coverage_why"] = "(n/a — not a coverage task)"; continue
            ok, why = fn(case)
            v[key] = ok; v[f"{key}_why"] = why
            if ok is None:
                # judge infra hiccuped — NOT a task defect; note and keep going
                v[f"{key}_judge_err"] = True; judge_errs += 1
                print(f"  ~ JUDGE_ERR    {rel}  [{key}] {why}")
                continue
            if not ok:
                failed += 1; stopped = True
                print(f"  ✗ {label:<13} {rel}  — {why}")
                break
        rows.append((rel, v))
        if not stopped:
            last = (v.get("rubric_why") or v.get("answerable_why") or
                    v.get("verifier_why") or v.get("valid_why", ""))
            warn = "" if sol_ok else "  ⚠ " + sol_why
            print(f"  ✓ OK          {rel}  — {last}{warn}")

    tail = f", {judge_errs} judge-errs (not task defects)" if judge_errs else ""
    print(f"\n===== {len(cases)-failed}/{len(cases)} OK, {failed} flagged{tail} =====")

    if args.report:
        # bucket histogram for the header
        from collections import Counter
        hist = Counter(bucket(v) for _, v in rows)
        lines = ["# Task bench — meta-evaluation of generated env quality\n",
                 f"{len(cases)-failed}/{len(cases)} OK · " +
                 " · ".join(f"{k}={n}" for k, n in hist.most_common()) + "\n",
                 "Gates: ① valid · ② builds · ④ verifier · ⑤ coverage · ③ answerable(LLM) · "
                 "⑦ rubric(LLM) · ⚠ solution presence\n",
                 "| case | verdict | ① valid | ② builds | ④ verifier | ⑤ cov | ③ answerable | ⑦ rubric | ⚠ sol |",
                 "|---|---|---|---|---|---|---|---|---|"]
        for rel, v in rows:
            b = bucket(v)
            cell = lambda k: v.get(f"{k}_why", "-") or "-"
            lines.append(f"| `{rel}` | **{b}** | {cell('valid')} | {cell('builds')} | "
                         f"{cell('verifier')} | {cell('coverage')} | {cell('answerable')} | "
                         f"{cell('rubric')} | {cell('solution')} |")
        Path(args.report).write_text("\n".join(lines) + "\n")
        print(f"report: {args.report}")

    sys.exit(failed)

if __name__ == "__main__":
    main()

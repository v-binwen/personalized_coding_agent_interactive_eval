#!/usr/bin/env python3
"""task-gen.py — single entry point for the whole task-generator pipeline.

The pipeline turns the task taxonomy into graded, persona-driven Copilot-CLI evaluations,
in four stages. Each stage is a subcommand of this one script (no other files in
src/scripts/ — this absorbed the former gen_all_cases / run_meta_skill /
run_meta_skill_pipeline / run_skill_tasks / sample_eval / _env scripts).

    taxonomy.md ──gen-skill──▶ generator skills ──gen-cases──▶ Harbor tasks ──run──▶ graded jobs
                                                                              └────sample (spot-check one per skill)

USAGE
    src/scripts/task-gen.py <subcommand> [args]
    src/scripts/task-gen.py --help        # this help / subcommand summary

SUBCOMMANDS
    gen-skill <case...> [--family X] [--list] [--no-skip|--force]
        AUTHOR generator skill(s) from taxonomy case(s) by running the gen-skill meta-skill
        (claude-code reads gen-skill.md + one taxonomy row over CAPI, writes the builder +
        <Family>/<sub-skill>.md + an example case). Routing:
            gen-skill B2                 one case      -> single meta-skill run
            gen-skill B2 B3 D1           several ids    -> batch (resumable, one log per case)
            gen-skill --family B         a whole family -> batch over its pending rows
            gen-skill --list             dry run        -> print what WOULD run, then exit
        Skip mode (batch only): by default ✅-done rows are SKIPPED (so re-running only
        picks up what's still 🔲). Pass --no-skip (alias --force) to (re)generate ✅ rows too.

    gen-cases [<skill>...]
        USE the skills to mass-produce real Harbor task cases. With no args, runs EVERY
        skill; give one or more (e.g. gen-cases H-Sandbox/api-probe) to restrict to those.
        For each skill it drives agen.py (a CAPI planner picks the builder call; the BUILD
        itself is deterministic) once per seed repo until the skill has ~PER_SKILL cases.
        Resumable (skills already at the target are skipped) and guarded by a disk/inode
        watchdog (each repo-snapshot case is ~3 MB).

    run
        RUN the generated tasks through Harbor and rubric-grade them. Rebuilds each
        dataset's dataset.toml, runs the persona->Copilot-CLI loop per dataset, extracts
        transcripts, fills the satisfaction questionnaire (eval.py), scores, and renders
        the per-case HTML viewer. Use AGENT=oracle for a no-CAPI self-check.

    sample
        SAMPLE one case per skill end-to-end through e2e_persona.py (real Copilot + grade +
        viz), sequential and bounded so overnight CAPI/container cost stays predictable.
        Writes a scorecard to logs/sample-eval-results.tsv.

    status
        Read-only roll-up of where the pipeline stands — no CAPI, no writes. Shows the
        taxonomy ✅/🔲 split, the number of generator skills, how many Harbor cases exist
        (and how many are persona-filled vs still {{PERSONA}} templates), how many Harbor
        jobs have run, and the per-skill / per-family case counts.

INPUTS
    gen-skill   positional taxonomy case ids + flags (above). Other knobs via env.
    gen-cases   positional skill name(s), optional (default: all / SKILLS env). Other knobs via env.
    run / sample   env vars only (table below).

ENV VARS (all optional; shown with defaults)
    common
        MODEL=claude-haiku-4-5        model id (gen-skill/gen-cases planner, claude-code)
        PYBIN=<current python>        interpreter used for sub-scripts
        CC_ADK_ENV=<auto>             path to adk-measurement/.env holding the gho_ token;
                                      auto-located, or bypass with CC_GITHUB_COPILOT_TOKEN
    gen-skill (batch)
        ONLY_PENDING=1                default skip mode; 0 = include ✅-done (same as --no-skip)
        STOP_ON_FAIL=0                1 = abort the batch on the first failing case
        LOG_DIR=logs/gen-skill-pipeline   per-case logs + summary.tsv
    gen-cases
        PER_SKILL=10                  target case count per skill
        SKILLS="<a b ...>"            restrict to these skills (overridden by positional args)
        REPOS="<owner/repo ...>"      seed repos to draw environments from
        MIN_INODES=2000000            watchdog floor: abort below this many free inodes
        MIN_KB=20000000               watchdog floor: abort below this many free KB (~20 GB)
    run
        AGENT=claude-code             agent under test; AGENT=oracle = no-CAPI self-check
        CATEGORY=<all>                substring filter over dataset keys (family or sub-skill)
        TASK=<all>                    task-name glob within a dataset
        GRADE=1 / VIZ=1               0 to skip rubric grading / HTML viz
        (WORKERS / COPILOT_MODEL / ... are passed through to run_persona)
    sample
        SUBS="<Family/sub ...>"       skills to sample (default: one per family)
        PERSONA=src/personas/profiles/dev_skeptical_senior.json
        MIN_REWARD=0.0                record low scores, don't fail the run

EXAMPLES
    src/scripts/task-gen.py gen-skill B2                       # one skill from case B2
    src/scripts/task-gen.py gen-skill --family B               # all pending B-family skills
    src/scripts/task-gen.py gen-skill --list                   # preview all pending, don't run
    src/scripts/task-gen.py gen-skill --family B --force       # ALL B rows incl. ✅ (no skip)
    src/scripts/task-gen.py gen-cases                          # cases for every skill
    PER_SKILL=15 src/scripts/task-gen.py gen-cases H-Sandbox/api-probe   # one skill, ~15 cases
    AGENT=oracle CATEGORY=H-Sandbox src/scripts/task-gen.py run
    src/scripts/task-gen.py sample
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# UserSimulation/  (this file is src/scripts/task-gen.py)
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TASKGEN = REPO_ROOT / "src" / "task-generator"
LIB = TASKGEN / "_lib"
HARBOR = REPO_ROOT / "src" / "harbor"          # the decoupled Harbor engine (was test-harbor/)
JOBS_DIR = REPO_ROOT / "data" / "jobs"         # structured data output (was test-harbor/jobs/)
PYBIN = os.environ.get("PYBIN", sys.executable)


# ───────────────────────── env / token / reward helpers ─────────────────────────
# (was src/scripts/_env.py — the gho_ Copilot token lives in a sibling adk-measurement/.env)

def find_adk_env() -> Path | None:
    """Path to the adk-measurement/.env holding the gho_ token, or None.

    Honours an already-set CC_ADK_ENV; otherwise searches the layouts these scripts
    actually run in. The real file is a SIBLING of copilot-cli/, which is why
    src.config's child-of-PROJECT_ROOT default misses it.
    """
    env = os.environ.get("CC_ADK_ENV")
    if env and Path(env).is_file():
        return Path(env)
    candidates = [
        REPO_ROOT.parent / "adk-measurement" / ".env",          # copilot-cli/adk-measurement
        REPO_ROOT.parent.parent / "adk-measurement" / ".env",   # project/adk-measurement  ← real
        REPO_ROOT.parent.parent.parent / "adk-measurement" / ".env",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    return None


def ensure_adk_env() -> Path | None:
    """Find the .env and export CC_ADK_ENV so src.config can resolve the token.

    No-op if a gho_ token is already provided directly (CC_GITHUB_COPILOT_TOKEN /
    GITHUB_COPILOT_TOKEN). Returns the path used, or None (callers decide if fatal —
    oracle runs don't need a token).
    """
    if os.environ.get("CC_GITHUB_COPILOT_TOKEN") or os.environ.get("GITHUB_COPILOT_TOKEN"):
        return None
    env = find_adk_env()
    if env is not None:
        os.environ["CC_ADK_ENV"] = str(env)
    return env


def capi_token() -> tuple[str, str]:
    """(CAPI_BASE_URL, gho_ token), resolving CC_ADK_ENV first. Raises if no token."""
    ensure_adk_env()
    # import lazily, after CC_ADK_ENV is set, so src.config reads the right .env
    sys.path.insert(0, str(REPO_ROOT))
    from src.config import CAPI_BASE_URL, copilot_token  # noqa: E402

    token = copilot_token()
    if not token.startswith("gho_"):
        raise SystemExit("ERROR: no gho_ token (set CC_ADK_ENV or CC_GITHUB_COPILOT_TOKEN)")
    return CAPI_BASE_URL, token


def job_reward(job_dir: str | os.PathLike) -> float | None:
    """Best satisfaction reward across the result.json files in a Harbor job dir.

    None if the job has no parseable reward yet (still running / broken).
    """
    best: float | None = None
    for rj in glob.glob(os.path.join(str(job_dir), "*", "result.json")):
        try:
            data = json.load(open(rj))
            r = data.get("verifier_result", {}).get("rewards", {}).get("reward")
        except Exception:
            r = None
        if r is not None:
            best = r
    return best


def latest_job() -> Path | None:
    jobs = sorted(JOBS_DIR.glob("persona-*"), key=lambda p: p.stat().st_mtime)
    return jobs[-1] if jobs else None


# ───────────────────────────── gen-skill (single) ─────────────────────────────
# (was run_meta_skill.py — let a model READ gen-skill.md and DO it, via claude-code over CAPI)

def _run_meta_skill(argv: list[str]) -> int:
    if len(argv) < 1:
        print('usage: tg gen-skill "<taxonomy case, e.g. B2 or \'D1 Git operations\'>"',
              file=sys.stderr)
        return 1
    case = argv[0]
    claude_bin = os.environ.get("CLAUDE_BIN", "/home/jintao/.local/bin/claude")
    model = os.environ.get("MODEL", "claude-haiku-4-5")

    # CC_ADK_ENV resolution + CAPI base + gho_ token (raises if no token)
    capi_base_url, token = capi_token()

    skill = (TASKGEN / "gen-skill.md").read_text(encoding="utf-8")
    taxonomy = (TASKGEN / "taxonomy.md").read_text(encoding="utf-8")

    prompt = f"""You are executing a meta-skill that generates a task-generator skill.

Here is the meta-skill you must follow (gen-skill/SKILL.md):
-----8<----- gen-skill -----8<-----
{skill}
-----8<----- end gen-skill -----8<-----

Here is the task taxonomy (your INPUT is one row of it):
-----8<----- taxonomy -----8<-----
{taxonomy}
-----8<----- end taxonomy -----8<-----

YOUR TASK: follow the gen-skill procedure for taxonomy case: "{case}".
Concretely:
 1. Pick the environment strategy and the per-class rubric for this case.
 2. If no existing _lib builder fits, write a new src/task-generator/_lib/build_<name>.py
    (same shape as build_issue_env.py / build_repo_qa.py) that emits a Harbor-valid task
    under task/<Family>/<sub-skill>/<case>/.
 3. Write the skill file src/task-generator/<Family>/<sub-skill>.md.
 4. Generate one example case and confirm the environment is real (docker build if a real env).
 5. Mark the case as done in taxonomy.md.
Edit the files directly in this repo. Obey all the Harbor rules in the gen-skill knowledge
section. Report what you created."""

    print("===== running gen-skill via claude-code over CAPI =====")
    print(f"  case   : {case}")
    print(f"  model  : {model}")
    print(f"  CAPI   : {capi_base_url}    token: {token[:7]}...")
    print()

    # CAPI rejects the first-party-only "advisor-tool-2026-03-01" beta header that claude-code
    # attaches as nonessential traffic (=> 400 unsupported beta header). Harbor's built-in
    # claude-code agent disables this internally; when we invoke `claude --print` directly we
    # must do it ourselves, or every gen-skill run dies on a 400 before producing anything.
    env = {
        **os.environ,
        "ANTHROPIC_BASE_URL": capi_base_url,
        "ANTHROPIC_AUTH_TOKEN": token,
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "COPILOT_GITHUB_TOKEN": token,
        "GH_TOKEN": token,
        "GITHUB_TOKEN": token,
    }
    rc = subprocess.run(
        [claude_bin, "--print", "--permission-mode", "acceptEdits", "--model", model, prompt],
        cwd=REPO_ROOT, env=env,
    ).returncode

    print()
    print("===== done. review the new skill + builder + case, then run the self-evolve loop")
    print("from gen-skill.md (The self-evolve loop): for each round, generate a batch with the")
    print("builder, then  inject_persona.py → tg run → eval.py , read the easy−hard")
    print("discrimination, and edit the builder/gen-skill before the next round.")
    return rc


# ───────────────────────────── gen-skill (batch) ─────────────────────────────
# (was run_meta_skill_pipeline.py — drive gen-skill over many taxonomy cases, resumable)

_ID_RE = re.compile(r"^[A-H][0-9]+$")


def _harvest(taxonomy: Path) -> list[tuple[str, str, str]]:
    """Parse taxonomy.md table rows -> [(id, status, name)].

    Rows look like:  | B2 | Call-site / impact trace | "..." | 🔲 |
    status is 'done' if the row contains ✅, 'pending' if 🔲, else 'unknown'.
    """
    rows: list[tuple[str, str, str]] = []
    for line in taxonomy.read_text(encoding="utf-8").splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.split("|")]
        cells = [c for c in cells if c != ""] if cells and cells[0] == "" else cells
        if len(cells) < 2:
            continue
        cid = cells[0]
        if not _ID_RE.match(cid):
            continue
        name = cells[1] if len(cells) > 1 else ""
        status = "done" if "✅" in line else "pending" if "🔲" in line else "unknown"
        rows.append((cid, status, name))
    return rows


def _run_meta_skill_pipeline(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="task-gen.py gen-skill", add_help=True)
    ap.add_argument("ids", nargs="*", help="explicit case ids (e.g. B2 B3 D1)")
    ap.add_argument("--family", help="restrict to a family letter (e.g. B)")
    ap.add_argument("--list", dest="list_only", action="store_true",
                    help="show what WOULD run, then exit")
    ap.add_argument("--no-skip", "--force", dest="no_skip", action="store_true",
                    help="also (re)run cases already marked ✅ done (default: skip them)")
    args = ap.parse_args(argv)

    taxonomy = TASKGEN / "taxonomy.md"
    model = os.environ.get("MODEL", "claude-haiku-4-5")
    # default = skip done (ONLY_PENDING env stays as the default); --no-skip/--force overrides
    only_pending = (os.environ.get("ONLY_PENDING", "1") == "1") and not args.no_skip
    stop_on_fail = os.environ.get("STOP_ON_FAIL", "0") == "1"
    log_dir = Path(os.environ.get("LOG_DIR", REPO_ROOT / "logs" / "gen-skill-pipeline"))

    if not taxonomy.is_file():
        print(f"ERROR: taxonomy not found: {taxonomy}", file=sys.stderr)
        return 1

    rows = _harvest(taxonomy)
    name_of = {cid: name for cid, _, name in rows}
    want = set(args.ids)

    run_ids: list[str] = []
    for cid, status, _ in rows:
        if want and cid not in want:
            continue
        if args.family and cid[0] != args.family:
            continue
        if only_pending and status == "done":
            continue
        run_ids.append(cid)

    if not run_ids:
        print("Nothing to run (no matching pending cases). "
              "Pass --no-skip (or --force) to include ✅-done cases.")
        return 0

    print("===== gen-skill pipeline =====")
    print(f"  model        : {model}")
    print(f"  only-pending : {int(only_pending)}   stop-on-fail: {int(stop_on_fail)}")
    print(f"  log dir      : {log_dir}")
    print(f"  cases ({len(run_ids)}):")
    for cid in run_ids:
        print(f"    {cid:<4} {name_of.get(cid, '')}")
    print()

    if args.list_only:
        print("(--list: not running)")
        return 0

    log_dir.mkdir(parents=True, exist_ok=True)
    summary = log_dir / "summary.tsv"
    summary.write_text("")

    n = ok = fail = 0
    env = {**os.environ, "MODEL": model}
    for cid in run_ids:
        n += 1
        name = name_of.get(cid, "")
        log = log_dir / f"{cid}.log"
        print(f"----- [{n}/{len(run_ids)}] {cid} — {name} -----")
        print(f"  log: {log}")

        start = time.monotonic()
        with open(log, "w") as lf:
            rc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "gen-skill", cid],
                                stdout=lf, stderr=subprocess.STDOUT, env=env).returncode
        dur = int(time.monotonic() - start)
        if rc == 0:
            ok += 1
            st = "OK"
            print(f"  ✓ done in {dur}s")
        else:
            fail += 1
            st = f"FAIL(rc={rc})"
            print(f"  ✗ failed (rc={rc}) in {dur}s — see {log}")
        with open(summary, "a") as sf:
            sf.write(f"{cid}\t{st}\t{dur}s\t{name}\n")

        if st != "OK" and stop_on_fail:
            print(f"STOP_ON_FAIL=1: aborting after {cid}")
            break

    print()
    print(f"===== pipeline done: {ok} ok, {fail} failed (of {n}) =====")
    print(f"summary: {summary}")
    print(summary.read_text(), end="")
    return 0


def _gen_skill(rest: list[str]) -> int:
    """One case + no batch flags -> single meta-skill run; otherwise the batch pipeline.

    `gen-skill B2`                                  -> single case
    `gen-skill B2 B3` / --family / --list / --force  -> batch (resumable)
    """
    batch_flags = {"--family", "--list", "--all", "--no-skip", "--force"}
    positional = [a for a in rest if not a.startswith("-")]
    has_batch_flag = any(a in batch_flags for a in rest)
    # --all is an alias for "the pipeline over every pending case" (no ids); the pipeline
    # already defaults to all-pending when given no ids, so just strip it.
    rest = [a for a in rest if a != "--all"]

    if len(positional) == 1 and not has_batch_flag:
        return _run_meta_skill(positional)
    return _run_meta_skill_pipeline(rest)


# ───────────────────────────────── gen-cases ─────────────────────────────────
# (was gen_all_cases.py — batch-generate cases for EVERY factory skill via agen.py)

_REPOS_DEFAULT = (
    "psf/requests psf/requests-html pallets/flask pallets/click "
    "psf/black django/django sqlalchemy/alembic kennethreitz/records "
    "benoitc/gunicorn pytest-dev/pytest"
)


def _disk_ok(min_inodes: int, min_kb: int) -> bool:
    """True while free inodes and free space are above the floors."""
    st = os.statvfs(REPO_ROOT)
    free_inodes = st.f_favail
    free_kb = (st.f_bavail * st.f_frsize) // 1024
    if free_inodes < min_inodes:
        print(f"WATCHDOG: free inodes {free_inodes} < {min_inodes} — stop")
        return False
    if free_kb < min_kb:
        print(f"WATCHDOG: free KB {free_kb} < {min_kb} — stop")
        return False
    return True


def _case_count(sub: str) -> int:
    """Number of cases (task.toml files) under task/<sub>."""
    base = REPO_ROOT / "task" / sub
    return sum(1 for _ in base.rglob("task.toml")) if base.exists() else 0


def _normalize_skill(name: str) -> str:
    """Accept a skill given with or without the .md suffix -> always '<Family>/<sub>.md'."""
    return name if name.endswith(".md") else f"{name}.md"


def _discover_skills(explicit: list[str] | None = None) -> list[str]:
    """Skills to generate cases for, in priority order:
    explicit args (positional) > SKILLS env > every skill under src/task-generator/."""
    if explicit:
        return [_normalize_skill(s) for s in explicit]
    if os.environ.get("SKILLS"):
        return [_normalize_skill(s) for s in os.environ["SKILLS"].split()]
    skills: list[str] = []
    for md in TASKGEN.rglob("*.md"):
        if "_archive" in md.parts:
            continue
        if md.name in {"gen-skill.md", "README.md", "taxonomy.md"}:
            continue
        skills.append(str(md.relative_to(TASKGEN)))
    return sorted(skills)


def _gen_cases(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="task-gen.py gen-cases", add_help=True)
    ap.add_argument("skills", nargs="*",
                    help="skill(s) to generate cases for, e.g. H-Sandbox/api-probe "
                         "(default: all skills, or the SKILLS env var)")
    ap.add_argument("--list", dest="list_only", action="store_true",
                    help="show each skill's current vs target case count, then exit (no CAPI)")
    args = ap.parse_args(argv)

    per_skill = int(os.environ.get("PER_SKILL", "10"))
    min_inodes = int(os.environ.get("MIN_INODES", "2000000"))   # abort below this many free inodes
    min_kb = int(os.environ.get("MIN_KB", "20000000"))          # abort below this many free KB (~20GB)
    model = os.environ.get("MODEL", "claude-haiku-4-5")         # planner model (cheap)
    repos = os.environ.get("REPOS", _REPOS_DEFAULT).split()
    skills = _discover_skills(args.skills)

    missing = [s for s in skills if not (TASKGEN / s).is_file()]
    if missing:
        print(f"ERROR: skill file(s) not found under {TASKGEN}: {', '.join(missing)}",
              file=sys.stderr)
        return 1

    if args.list_only:
        print(f"===== gen-cases --list: {len(skills)} skills, target ~{per_skill} each =====")
        todo = 0
        for skill in skills:
            sub = skill[:-3] if skill.endswith(".md") else skill
            have = _case_count(sub)
            need = max(0, per_skill - have)
            todo += need
            mark = "ok" if need == 0 else f"+{need}"
            print(f"  {sub:<40} {have:>3}/{per_skill}  {mark}")
        print(f"----- would generate ~{todo} more case(s) across {len(skills)} skill(s) -----")
        return 0

    ensure_adk_env()
    print(f"===== gen-cases: {len(skills)} skills, target ~{per_skill} cases each =====")
    print(f"  planner model: {model}   repos: {len(repos)}")
    summary = REPO_ROOT / "logs" / "gen-cases-summary.tsv"
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text("")

    watchdog_stop = False
    for skill in skills:
        sub = skill[:-3] if skill.endswith(".md") else skill   # B-Exploration/codebase-qa
        before = _case_count(sub)
        print(f"----- {skill}  (have {before}) -----")
        ri = 0
        while _case_count(sub) < per_skill:
            if not _disk_ok(min_inodes, min_kb):
                print("  aborting batch (disk watchdog)")
                with open(summary, "a") as f:
                    f.write("WATCHDOG_STOP\n")
                watchdog_stop = True
                break
            repo = repos[ri % len(repos)]
            ri += 1
            if ri > len(repos) + 4:
                print(f"  exhausted repos for {skill} (have {_case_count(sub)})")
                break
            try:
                subprocess.run(
                    [PYBIN, str(LIB / "agen.py"), str(TASKGEN / skill),
                     "--model", model,
                     "--want", f"{repo} (generate a few tiered cases)"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=180, check=True,
                )
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                print(f"    (agen failed on {repo} — continuing)")
        if watchdog_stop:
            break
        after = _case_count(sub)
        with open(summary, "a") as f:
            f.write(f"{sub}\t{before}\t{after}\n")
        print(f"  {sub}: {before} -> {after} cases")

    total = sum(1 for p in (REPO_ROOT / "task").rglob("task.toml")
                if "_archive" not in p.parts)
    print("===== gen-cases done =====")
    print(f"total cases: {total}")
    try:
        size = subprocess.run(["du", "-sh", str(REPO_ROOT / "task")],
                              capture_output=True, text=True).stdout.split("\t")[0]
    except Exception:
        size = "?"
    print(f"task/ size : {size}")
    print(summary.read_text(), end="")
    return 0


# ─────────────────────────────────── run ───────────────────────────────────
# (was run_skill_tasks.py — wire skill-generated tasks into Harbor and run + grade them)

def _discover_datasets(task_root: Path, category: str) -> list[str]:
    """Dataset dirs = dirs that DIRECTLY hold a case folder (a */task.toml), at any depth,
    excluding _archive. Returns relative keys under task/, optionally filtered to those whose
    path contains `category`."""
    keys = set()
    for toml in task_root.rglob("task.toml"):
        if "_archive" in toml.parts:
            continue
        # dataset dir = parent of the case dir = grandparent of task.toml
        rel = toml.parent.parent.relative_to(task_root).as_posix()
        if category and category not in rel:
            continue
        keys.add(rel)
    return sorted(keys)


def _run() -> int:
    ensure_adk_env()

    agent = os.environ.get("AGENT", "claude-code")
    task = os.environ.get("TASK", "")          # task-name glob within a dataset, empty = all
    category = os.environ.get("CATEGORY", "")  # substring filter over dataset keys, empty = all
    task_root = REPO_ROOT / "task"
    dataset_rel = "UserSimulation/task"

    print("===== [1/N] rebuild per-dataset dataset.toml =====")
    subprocess.run([PYBIN, str(LIB / "sync_dataset.py")], check=True)

    cats = _discover_datasets(task_root, category)
    if not cats:
        print(f"no dataset dir with tasks found under {task_root} (CATEGORY={category or 'ALL'})")
        return 1

    run_jobs: list[Path] = []
    for cat in cats:
        print(f"===== Harbor run: dataset={cat} (agent={agent}, task={task or 'ALL'}) =====")
        # run_persona uses PERSONA as the --include-task-name glob; treat it as the task filter
        env = {**os.environ, "TASK_DIR": f"{dataset_rel}/{cat}", "PERSONA": task, "AGENT": agent,
               "PYTHONPATH": str(REPO_ROOT)}
        subprocess.run([sys.executable, "-m", "src.scripts.run_persona"],
                       cwd=str(REPO_ROOT.parent), env=env, check=True)
        nj = latest_job()
        if nj is not None:
            run_jobs.append(nj)

    print("===== extract transcripts =====")
    if subprocess.run([PYBIN, str(HARBOR / "extract_cases.py")]).returncode != 0:
        print("(extract_cases skipped/failed, non-blocking)")

    # eval.py fills the REAL per-dimension satisfaction reward on the host (the in-Harbor reward
    # is a 0.0 placeholder). Must run before scorecard/viz. Skipped for oracle (no transcript to
    # judge). Opt out with GRADE=0.
    print("===== rubric grade (satisfaction questionnaire) =====")
    if agent != "oracle" and os.environ.get("GRADE", "1") != "0":
        for job in run_jobs:
            if subprocess.run([PYBIN, str(LIB / "eval.py"), str(job)]).returncode != 0:
                print(f"(eval.py skipped/failed for {job})")

    print("===== score =====")
    for job in run_jobs:
        if subprocess.run([PYBIN, str(HARBOR / "evaluate_jobs.py"), str(job)]).returncode != 0:
            print(f"(evaluate_jobs skipped/failed for {job})")

    # Auto-render the case-by-case HTML viewer. Runs AFTER eval.py so the questionnaire is filled.
    # Opt out with VIZ=0.
    if os.environ.get("VIZ", "1") != "0":
        print("===== visualize =====")
        for job in run_jobs:
            ok = subprocess.run([PYBIN, str(HARBOR / "viz_case.py"), str(job)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
            print(f"  viz: file://{job}/case-viz.html" if ok else f"  (viz skipped/failed for {job})")

    print(f"jobs this run: {' '.join(str(j) for j in run_jobs) or 'none'}")
    print("===== done =====")
    return 0


# ────────────────────────────────── sample ──────────────────────────────────
# (was sample_eval.py — one case per skill through e2e_persona.py: real Copilot + grade + viz)

_SUBS_DEFAULT = (
    "B-Exploration/codebase-qa B-Exploration/call-site-trace "
    "C-Diagnostics/perf-profiling D-Execution/branch-pr-management "
    "E-Communication/pr-description F-Verification/edge-case-hunting "
    "G-Environment/toolchain-setup H-Sandbox/api-probe"
)


def _sample() -> int:
    ensure_adk_env()
    persona = os.environ.get("PERSONA", "src/personas/profiles/dev_skeptical_senior.json")
    min_reward = os.environ.get("MIN_REWARD", "0.0")  # sampling: record low scores, don't fail
    subs = os.environ.get("SUBS", _SUBS_DEFAULT).split()

    results = REPO_ROOT / "logs" / "sample-eval-results.tsv"
    results.parent.mkdir(parents=True, exist_ok=True)
    rows = ["skill\tcase\treward\tviz"]

    print(f"===== sample: {len(subs)} skills, 1 case each (persona={Path(persona).name}) =====")
    for sub in subs:
        tomls = list((REPO_ROOT / "task" / sub).rglob("task.toml")) \
            if (REPO_ROOT / "task" / sub).exists() else []
        if not tomls:
            print(f"----- {sub}: NO CASE, skip")
            rows.append(f"{sub}\t-\tNO_CASE\t-")
            continue
        case_dir = tomls[0].parent
        rel = case_dir.relative_to(REPO_ROOT).as_posix()
        print(f"----- {sub}  ({rel}) -----")

        log = Path("/tmp") / f"sample_{sub.replace('/', '_')}.log"
        with open(log, "w") as lf:
            try:
                rc = subprocess.run(
                    [PYBIN, str(REPO_ROOT / "src" / "eval" / "e2e_persona.py"),
                     "--task", rel, "--persona", persona, "--min-reward", min_reward],
                    stdout=lf, stderr=subprocess.STDOUT, timeout=500,
                ).returncode
            except subprocess.TimeoutExpired:
                rc = 124

        job = latest_job()
        reward = job_reward(job) if job else None
        reward_s = reward if reward is not None else "ERR"
        viz = f"{job}/case-viz.html" if job else "-"
        print(f"  reward={reward_s}  rc={rc}  viz=file://{viz}")
        rows.append(f"{sub}\t{case_dir.name}\t{reward_s}\tfile://{viz}")

    results.write_text("\n".join(rows) + "\n")
    print()
    print("===== sample done =====")
    # pretty-print the TSV (column -t equivalent)
    parsed = [r.split("\t") for r in rows]
    widths = [max(len(r[col]) for r in parsed if col < len(r))
              for col in range(max(len(r) for r in parsed))]
    for r in parsed:
        print("  ".join(c.ljust(widths[i]) for i, c in enumerate(r)))
    print(f"results: {results}")
    return 0


# ───────────────────────────────── status ─────────────────────────────────
# (read-only roll-up of where the pipeline stands: taxonomy → skills → cases → jobs)

def _persona_filled(case_dir: Path) -> bool:
    """A case is 'persona-filled' once its instruction.md no longer has the {{PERSONA}}
    placeholder (i.e. inject_persona.py has run on it)."""
    inst = case_dir / "instruction.md"
    try:
        return "{{PERSONA}}" not in inst.read_text(encoding="utf-8")
    except OSError:
        return False


def _status() -> int:
    taxonomy = TASKGEN / "taxonomy.md"
    rows = _harvest(taxonomy) if taxonomy.is_file() else []
    done = sum(1 for _, s, _ in rows if s == "done")
    pending = sum(1 for _, s, _ in rows if s == "pending")

    skills = _discover_skills()
    task_root = REPO_ROOT / "task"
    tomls = [p for p in task_root.rglob("task.toml") if "_archive" not in p.parts] \
        if task_root.exists() else []
    filled = sum(1 for p in tomls if _persona_filled(p.parent))
    jobs = sorted(JOBS_DIR.glob("persona-*")) if JOBS_DIR.exists() else []

    print("===== task-gen status =====")
    print(f"  taxonomy : {len(rows)} cases  ({done} ✅ done, {pending} 🔲 pending)")
    print(f"  skills   : {len(skills)} generator skill(s) under src/task-generator/")
    print(f"  cases    : {len(tomls)} Harbor task(s)  ({filled} persona-filled, "
          f"{len(tomls) - filled} still {{{{PERSONA}}}} template)")
    print(f"  jobs     : {len(jobs)} persona-* run(s) under data/jobs/")
    print()

    # per-skill case counts (the same view gen-cases --list shows, but for every skill)
    print("  per-skill cases:")
    by_family: dict[str, int] = {}
    for skill in skills:
        sub = skill[:-3] if skill.endswith(".md") else skill
        n = _case_count(sub)
        fam = sub.split("/", 1)[0]
        by_family[fam] = by_family.get(fam, 0) + n
        print(f"    {sub:<40} {n:>3}")
    print("  by family:")
    for fam in sorted(by_family):
        print(f"    {fam:<20} {by_family[fam]:>4}")
    return 0


# ──────────────────────────────── dispatcher ────────────────────────────────

USAGE = """task-gen.py — task-generator pipeline (one entry point)

  task-gen.py gen-skill <case...> [--family X] [--list] [--force]   author generator skill(s) from taxonomy
  task-gen.py gen-cases [<skill>...] [--list]             mass-produce Harbor task cases from the skill(s)
  task-gen.py run                                         run the generated tasks through Harbor + grade
  task-gen.py sample                                      end-to-end sample: one case per skill + viz
  task-gen.py status                                      read-only roll-up: taxonomy / skills / cases / jobs

gen-cases / run / sample read their knobs from env vars (SKILLS, PER_SKILL, AGENT,
TASK, CATEGORY, SUBS, PERSONA, MODEL, ...) — e.g.  PER_SKILL=15 task-gen.py gen-cases ,
AGENT=oracle CATEGORY=H-Sandbox task-gen.py run .  See the file header for the full env table.
"""


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0

    cmd, rest = argv[0], argv[1:]
    if cmd == "gen-skill":
        return _gen_skill(rest)
    if cmd == "gen-cases":
        return _gen_cases(rest)
    if cmd == "run":
        return _run()
    if cmd == "sample":
        return _sample()
    if cmd == "status":
        return _status()

    print(f"task-gen.py: unknown subcommand {cmd!r}\n", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

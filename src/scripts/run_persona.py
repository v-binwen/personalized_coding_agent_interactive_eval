#!/usr/bin/env python3
"""run_persona.py — run the "persona uses Copilot CLI" dataset through Harbor.

Python port of the former src/harbor/run_persona (same behavior, same env-var
interface). persona-uses-copilot/ is a local Harbor dataset: each member folder is
the SAME task (drive the Copilot CLI to build /app/fizzbuzz.py, then verify); the
only difference between members is the PERSONA. Each persona is played by Harbor's
built-in `claude-code` agent pointed at the GitHub Copilot API (CAPI); it DELEGATES
the coding to the real Copilot CLI running in the same container against CAPI. Both
authenticate with the SAME gho_ token. No mocks.

Usage:
    python -m src.scripts.run_persona                      # all personas
    PERSONA=fizzbuzz-grumpy python -m src.scripts.run_persona   # one persona
    AGENT=oracle python -m src.scripts.run_persona        # smoke (no CAPI cost)

Env overrides (identical to the old shell script):
    PERSONA=<member glob>   run a single persona (default: all)
    MODEL=claude-opus-4-8   claude-code model id (hyphenated). For AGENT=copilot-cli,
                            omit MODEL or set MODEL=auto to let Copilot route.
    COPILOT_MODEL=claude-opus-4.8   model the persona hands to `copilot` (dotted)
    CC_ADK_ENV=/path/.env   adk-measurement .env with GITHUB_COPILOT_TOKEN (auto-resolved)
    AGENT=claude-code|copilot-cli|user-enabled-copilot|oracle|nop
    WORKERS=2               concurrent trials
    JOB_NAME=...            override the timestamped job dir name
    VIZ=0                   skip the HTML viewer step
    PERSONA_DB / PERSONA_ID / PERSONA_FILE / PERSONA_SEED / PERSONA_SCENARIO
                            inject a task-decoupled persona as the agent's system prompt.
                            PERSONA_DB can be a JSON db, a .jsonl/.jsonl.gz file, or a
                            generated shard directory such as persona/persona_data/generated/...
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# repo root = .../User-Simulation-main (this file is src/scripts/)
REPO_TOP = Path(__file__).resolve().parents[2]
HERE = REPO_TOP / "src" / "harbor"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "harbor"))  # for `import sut`
DATA = REPO_TOP / "data"

PYBIN = os.environ.get("PYBIN", sys.executable)
HARBOR_BIN = os.environ.get("CC_HARBOR_BIN", shutil.which("harbor") or "harbor")
TASK_DIR = os.environ.get("TASK_DIR", str(HERE / "persona-uses-copilot"))
JOBS_DIR = str(DATA / "jobs")

ADK_ENV_DEFAULT = str(REPO_TOP.parent / "adk-measurement" / ".env")
DEFAULT_USER_SIMULATOR_MODEL = "auto"


def _run_py(args: list[str], **kw) -> subprocess.CompletedProcess:
    """Run a project python -m ... with PYTHONPATH set to the branch root."""
    env = {**os.environ, "PYTHONPATH": str(REPO_TOP)}
    return subprocess.run([PYBIN, *args], env=env, text=True, capture_output=True, **kw)


def resolve_token() -> tuple[str, str]:
    """(CAPI_BASE_URL, gho_token) via the project's own config helpers — the exact
    same credential path as the other runners. Falls back to a dummy token (oracle)."""
    res = _run_py(["-c",
        "try:\n"
        "    from src.config import CAPI_BASE_URL, copilot_token\n"
        "    print(CAPI_BASE_URL, copilot_token())\n"
        "except Exception as e:\n"
        "    import os\n"
        "    print(os.environ.get('CC_CAPI_BASE_URL','https://api.githubcopilot.com'),"
        " '')\n"
        "    print('WARN:', e, file=sys.stderr)\n"])
    out = (res.stdout or "").strip().split()
    if len(out) >= 2:
        return out[0], out[1]
    return "https://api.githubcopilot.com", ""


def render_persona(render_args: list[str], shell_quote: bool, output_format: str = "prompt") -> str:
    args = ["-m", "src.personas.render_system_prompt", *render_args]
    if output_format != "prompt":
        args += ["--format", output_format]
    if shell_quote:
        args.append("--shell-quote")
    res = _run_py(args)
    if res.returncode != 0:
        sys.stderr.write(res.stderr)
        raise SystemExit("ERROR: failed to render persona system prompt")
    return res.stdout.rstrip("\n") if shell_quote else res.stdout


def build_render_args(default_seed: str) -> list[str] | None:
    """Mirror the shell's three-way persona selection. None = no persona prompt."""
    db = os.environ.get("PERSONA_DB", "")
    pid = os.environ.get("PERSONA_ID", "")
    pfile = os.environ.get("PERSONA_FILE", "")
    seed = os.environ.get("PERSONA_SEED", "")
    scenario = os.environ.get("PERSONA_SCENARIO", "")
    if not (db or pfile or seed):
        return None
    args: list[str]
    if db:
        if pid:
            args = ["--db", db, "--id", pid]
        else:
            # If no explicit id is provided, pick one persona per run. The seed must
            # be explicit so the rendered prompt and raw persona JSON are identical.
            args = ["--db", db, "--random", "--seed", seed or default_seed]
    elif pfile:
        args = ["--persona", pfile]
    else:
        args = ["--generate", "--seed", seed]
    if scenario:
        args += ["--scenario", scenario]
    return args


def write_persona_prompt_template(job_name: str, persona_rendered: str) -> Path:
    """Prompt-template path for agents without a native system-prompt kwarg."""
    path = Path(tempfile.gettempdir()) / f"user-sim-persona-template-{job_name}.md"
    path.write_text(
        "# Simulated user persona\n\n"
        f"{persona_rendered.rstrip()}\n\n"
        "# Role boundary\n\n"
        "You are the simulated user, not the coding agent being evaluated. Stay in "
        "character as the persona above. Your job is to ask the coding agent under "
        "test to do the work, observe its visible output and diff, steer with follow-up "
        "messages when needed, and decide whether the experience satisfies you. Do not "
        "edit source files directly, run shell commands, or claim that you will run "
        "tests locally. If code must change or verification is needed, ask the coding "
        "agent under test to do it.\n\n"
        "# Task instruction\n\n"
        "{{ instruction }}\n",
        encoding="utf-8",
    )
    return path


def _retarget_dataset(task_dir: str, sut_key: str, model: str, sut_mod) -> str:
    """Copy the dataset to a temp dir and rewrite every instruction.md to drive `sut_key`.
    Returns the temp dir path (to pass as harbor --path). copilot needs no retarget."""
    src = Path(task_dir)
    dst = Path("/tmp") / f"sut-{sut_key}-{src.name}"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    for instr in dst.glob("*/instruction.md"):
        instr.write_text(sut_mod.retarget_instruction(instr.read_text(), sut_key, model))
    return str(dst)


def _adapt_instruction_for_cli_driver(text: str, sut, model: str) -> str:
    """Make wrapper-style tasks executable by a tool-using simulator agent.

    The user-enabled-copilot wrapper owns the user/code-agent loop itself, so those
    tasks say the coding agent is "already active". A plain claude-code driver has
    no such wrapper; it must invoke the SUT CLI while still not editing code itself.
    """
    invoke = sut.invoke_guide.format(model=model)
    runtime = (
        "## Runtime harness for this run\n\n"
        f"The coding agent under test is {sut.label}. It is not already running; "
        "you must delegate the actual coding work to it from the terminal. Use "
        "shell commands only to install/invoke the coding agent under test and to "
        "inspect its visible output or git diff/status. Do not use Edit/Write, "
        "modify source files yourself, run tests, execute the deliverable, or "
        "inspect source files directly.\n\n"
        "Install/check the code agent if needed:\n\n"
        "```bash\n"
        f"{sut.install_guide}\n"
        "```\n\n"
        "Invoke the code agent with your user request in your own words:\n\n"
        "```bash\n"
        f"{invoke}\n"
        "```\n\n"
        "After each code-agent call, inspect the visible response and run "
        "`git diff --no-color` to observe the code-agent diff. You may use "
        "`git status --short` if needed to notice new files; for untracked new "
        "files, `git add -N <path> && git diff --no-color` is allowed only to "
        "make the diff visible. "
        "If the patch, explanation, or evidence is incomplete for your persona, "
        "send another code-agent prompt asking the code agent to provide or run "
        "the missing verification. Do not run that verification yourself. Do not "
        "stop after drafting the user request; actually invoke the code agent.\n"
    )
    text = text.replace(
        "The coding\n"
        "agent under test is already active. You should **not write code yourself**, edit\n"
        "files, run shell commands, or claim that you will run tests locally. Ask the\n"
        "coding agent",
        "The coding\n"
        f"agent under test is {sut.label}. You should **not write code yourself** or edit\n"
        f"files. You may run shell commands only to install/invoke {sut.short} and inspect\n"
        "its visible output or git diff/status. Do not run tests, execute the deliverable,\n"
        "or inspect source files directly; ask the coding agent for verification evidence.\n"
        "Ask the\n"
        "coding agent",
    )
    marker = "## User-visible"
    if marker in text and "## Runtime harness for this run" not in text:
        text = text.replace(marker, runtime + "\n" + marker, 1)
    elif "## Runtime harness for this run" not in text:
        text = runtime + "\n" + text
    return text


def _adapt_dataset_for_cli_driver(task_dir: str, sut, model: str, job_name: str) -> str:
    """Copy the task set and adapt instructions for a claude-code simulator driver."""
    src = Path(task_dir)
    dst = Path(tempfile.gettempdir()) / f"driver-claude-code-{job_name}-{src.name}"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    for instr in dst.glob("*/instruction.md"):
        instr.write_text(_adapt_instruction_for_cli_driver(instr.read_text(), sut, model))
    return str(dst)


def snapshot_tasks(
    job_dir: Path,
    task_dir: str,
    persona_rendered: str | None,
    persona_json: str | None,
    persona_source: list[str] | None,
) -> None:
    """Copy each case's instruction.md / task.toml / Dockerfile (and the injected
    persona) into its trial dir so the viewer can show what the agent actually got."""
    for trial in sorted(job_dir.glob("*/")):
        if not trial.is_dir():
            continue
        case_name = trial.name.split("__")[0]
        root = Path(task_dir)
        src = root if (root / "task.toml").is_file() else root / case_name
        if not src.is_dir():
            # Harbor may truncate long trial names. Fall back to a unique prefix
            # match so task/persona artifacts are still available to the judge.
            matches = [
                cand for cand in root.iterdir()
                if cand.is_dir()
                and (
                    cand.name.startswith(case_name)
                    or case_name.startswith(cand.name)
                )
            ]
            if len(matches) == 1:
                src = matches[0]
        if not src.is_dir():
            continue
        tdir = trial / "task"
        tdir.mkdir(parents=True, exist_ok=True)
        for f in ("instruction.md", "task.toml"):
            if (src / f).is_file():
                shutil.copy(src / f, tdir / f)
        rubric = src / "rubric.json"
        if not rubric.is_file():
            rubric = src / "environment" / "rubric.json"
        if rubric.is_file():
            shutil.copy(rubric, tdir / "rubric.json")
        if (src / "rubrics").is_dir():
            dst_rubrics = tdir / "rubrics"
            if dst_rubrics.exists():
                shutil.rmtree(dst_rubrics)
            shutil.copytree(src / "rubrics", dst_rubrics)
        df = src / "environment" / "Dockerfile"
        if df.is_file():
            shutil.copy(df, tdir / "Dockerfile")
        if persona_rendered:
            (tdir / "persona.txt").write_text(persona_rendered)
        if persona_json:
            try:
                parsed = json.loads(persona_json)
                (tdir / "persona.json").write_text(json.dumps(parsed, indent=2))
                pid = parsed.get("basic_information", {}).get("id") or parsed.get("id")
                if pid:
                    (tdir / "persona_id.txt").write_text(f"{pid}\n")
            except Exception:
                (tdir / "persona.json").write_text(persona_json)
        if persona_source:
            (tdir / "persona_source.json").write_text(
                json.dumps({"render_args": persona_source}, indent=2)
            )


def snapshot_copilot_model_calls(job_dir: Path) -> int:
    """Persist Copilot CLI auto-routing choices observed in raw JSONL logs."""
    total = 0
    for trial in sorted(job_dir.glob("*/")):
        agent_dir = trial / "agent"
        if not agent_dir.is_dir():
            continue
        calls: list[dict] = []
        seen: set[tuple[str, int, str, str]] = set()
        for path in sorted(agent_dir.rglob("*")):
            if not path.is_file() or path.suffix not in {".txt", ".jsonl"}:
                continue
            try:
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for line_no, raw in enumerate(lines, start=1):
                raw = raw.strip()
                if not raw.startswith("{"):
                    continue
                try:
                    event = json.loads(raw)
                except Exception:
                    continue
                data = event.get("data") if isinstance(event.get("data"), dict) else {}
                event_type = event.get("type")
                chosen_model = ""
                record: dict
                if event_type == "session.auto_mode_resolved":
                    chosen_model = str(data.get("chosenModel") or "")
                    if not chosen_model:
                        continue
                    record = {
                        "event": event_type,
                        "requested_model": "auto",
                        "chosen_model": chosen_model,
                        "routing_method": data.get("routingMethod"),
                        "reasoning_bucket": data.get("reasoningBucket"),
                        "confidence": data.get("confidence"),
                        "candidate_models": data.get("candidateModels"),
                        "available_models": data.get("availableModels"),
                        "timestamp": event.get("timestamp"),
                    }
                elif event_type == "model.call_start":
                    chosen_model = str(data.get("model") or "")
                    if not chosen_model:
                        continue
                    record = {
                        "event": event_type,
                        "chosen_model": chosen_model,
                        "turn_id": data.get("turnId"),
                        "timestamp": event.get("timestamp"),
                    }
                else:
                    continue
                rel = str(path.relative_to(trial))
                key = (rel, line_no, event_type, chosen_model)
                if key in seen:
                    continue
                seen.add(key)
                record["source"] = rel
                record["line"] = line_no
                calls.append(record)
        if calls:
            (agent_dir / "copilot-models.json").write_text(
                json.dumps({"calls": calls}, indent=2),
                encoding="utf-8",
            )
            total += len(calls)
    return total


def main() -> int:
    os.chdir(REPO_TOP)

    # Resolve CC_ADK_ENV so src.config.copilot_token() succeeds (optional _env helper,
    # then fall back to the real adk-measurement/.env). Empty token -> claude-code 401s.
    _run_py(["-m", "src.scripts._env", "export"])  # best-effort; ignore result
    os.environ.setdefault("CC_ADK_ENV", ADK_ENV_DEFAULT)

    agent = os.environ.get("AGENT", "claude-code")
    if agent in (
        "copilot-cli",
        "preinstalled-copilot",
        "user-enabled-copilot",
        "swe-together-copilot",
    ):
        # GitHub Copilot CLI's own router worked in previous runs. By default, do
        # not pass --model; let it choose. Set MODEL explicitly to force one.
        if (
            agent in ("user-enabled-copilot", "swe-together-copilot")
            and os.environ.get("USER_SIMULATOR_BACKEND", "").lower().replace("_", "-")
            in {"claude", "claude-code"}
        ):
            model_id = os.environ.get("MODEL", "claude-opus-4-8")
        else:
            model_id = os.environ.get("MODEL", "")
    else:
        model_id = os.environ.get("MODEL", "claude-opus-4-8")    # claude-code: hyphenated
    workers = os.environ.get("WORKERS", "2")
    persona = os.environ.get("PERSONA", "")

    capi_base_url, token = resolve_token()
    if agent not in ("oracle", "nop") and (not token or not token.startswith("gho_")):
        sys.stderr.write("ERROR: could not resolve a gho_ Copilot token from src.config\n")
        return 1
    if not token:
        token = "gho_dummy_token_for_oracle_runs"

    # ── SUT (system under test): the coding agent the persona DRIVES ──────────
    # Default copilot. SUT=claude-code retargets the task instructions + swaps env so
    # the persona drives Claude Code instead, without editing the source dataset.
    import sut as sut_mod  # src/harbor on path (added below)
    sut_key = os.environ.get("SUT", "copilot")
    the_sut = sut_mod.get(sut_key)
    # the model the persona hands to the SUT (dotted for copilot, hyphenated for cc)
    sut_model = os.environ.get("SUT_MODEL") or os.environ.get("COPILOT_MODEL") or the_sut.default_model
    job_name = os.environ.get("JOB_NAME") or "persona-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    job_dir = Path(JOBS_DIR) / job_name

    task_dir = TASK_DIR
    if sut_key != "copilot":
        task_dir = _retarget_dataset(TASK_DIR, sut_key, sut_model, sut_mod)
        print(f"  SUT             : {the_sut.label}  (dataset retargeted -> {task_dir})")
    if agent == "claude-code":
        task_dir = _adapt_dataset_for_cli_driver(task_dir, the_sut, sut_model, job_name)
        print(f"  driver dataset  : adapted for claude-code simulator -> {task_dir}")
    sut_env = sut_mod.resolve_env(the_sut, token, sut_model, capi_base_url)

    print(f"===== {datetime.now(timezone.utc)} persona-uses-copilot =====")
    user_model_for_agent = ""
    required_user_model_for_agent = ""
    if agent in ("user-enabled-copilot", "swe-together-copilot"):
        user_backend_for_agent = os.environ.get("USER_SIMULATOR_BACKEND", "copilot-cli")
        user_model_for_agent = os.environ.get("USER_MODEL") or model_id or "auto"
        required_user_model_for_agent = os.environ.get("REQUIRED_USER_MODEL", "")
        persona_model_display = user_model_for_agent
        if required_user_model_for_agent:
            persona_model_display += f"  (require chosenModel={required_user_model_for_agent})"
        else:
            persona_model_display += "  (record chosenModel per call)"
    else:
        persona_model_display = os.environ.get("USER_MODEL") or model_id or "auto"
    print(f"  agent (persona) : {agent}")
    print(f"  persona model   : {persona_model_display}  ({agent} -> CAPI)")
    print(f"  SUT model       : {sut_model}  (the agent the persona drives)")
    print(f"  CAPI            : {capi_base_url}")
    print(f"  token           : resolved ({len(token)} chars)")
    print(f"  job dir         : {job_dir}")
    print()

    cmd = [HARBOR_BIN, "run", "--path", task_dir, "--jobs-dir", JOBS_DIR,
           "--job-name", job_name, "--n-concurrent", workers, "--yes"]
    if persona:
        cmd += ["--include-task-name", f"*{persona}*"]

    # Process env for the harbor process. claude-code reads ANTHROPIC_BASE_URL; strip any
    # inherited Anthropic key so it doesn't shadow our Bearer token.
    proc_env = dict(os.environ)
    proc_env["ANTHROPIC_BASE_URL"] = capi_base_url
    proc_env["COPILOT_GITHUB_TOKEN"] = token
    proc_env["GH_TOKEN"] = token
    proc_env["GITHUB_TOKEN"] = token
    proc_env["PYTHONPATH"] = (
        str(REPO_TOP)
        if not proc_env.get("PYTHONPATH")
        else str(REPO_TOP) + os.pathsep + proc_env["PYTHONPATH"]
    )
    proc_env.pop("ANTHROPIC_API_KEY", None)
    proc_env.pop("ANTHROPIC_AUTH_TOKEN", None)

    # Render the persona (if selected) into the agent's --append-system-prompt. The
    # shell-quoted form survives Harbor's unquoted flag render; the plain form is saved.
    persona_sp = ""
    persona_rendered = None
    persona_json = None
    persona_json_path = None
    default_persona_seed = str(sum(ord(c) for c in job_name) % 1_000_000_000)
    render_args = build_render_args(default_persona_seed)
    if render_args is not None:
        persona_sp = render_persona(render_args, shell_quote=True)
        print(f"  persona (sysprompt): {len(persona_sp)} chars  [{' '.join(render_args)}]")
        try:
            persona_rendered = render_persona(render_args, shell_quote=False)
        except SystemExit:
            persona_rendered = None
        try:
            persona_json = render_persona(render_args, shell_quote=False, output_format="json")
            persona_json_path = Path(tempfile.gettempdir()) / f"user-sim-persona-{job_name}.json"
            persona_json_path.write_text(persona_json, encoding="utf-8")
        except SystemExit:
            persona_json = None

    if agent in ("oracle", "nop"):
        cmd += ["--agent", agent]
    elif agent in ("copilot-cli", "preinstalled-copilot"):
        if agent == "preinstalled-copilot":
            cmd += [
                "--agent-import-path",
                "src.harbor.user_enabled_copilot:PreinstalledCopilot",
            ]
        else:
            cmd += ["--agent", "copilot-cli"]
        if model_id and model_id != "auto":
            cmd += ["--model", model_id]
        if persona_rendered:
            template = write_persona_prompt_template(job_name, persona_rendered)
            cmd += ["--agent-kwarg", f"prompt_template_path={template}"]
        for k, v in sut_env.items():
            cmd += ["--agent-env", f"{k}={v}"]
        cmd += ["--agent-env", f"GH_TOKEN={token}",
                "--agent-env", f"COPILOT_GITHUB_TOKEN={token}",
                "--agent-env", f"GITHUB_TOKEN={token}"]
    elif agent in ("user-enabled-copilot", "swe-together-copilot"):
        cmd += ["--agent-import-path", "src.harbor.user_enabled_copilot:UserEnabledCopilot"]
        user_model = user_model_for_agent or "auto"
        cmd += ["--agent-kwarg", f"user_simulator_backend={user_backend_for_agent}",
                "--agent-kwarg", f"user_model={user_model}",
                "--agent-kwarg", f"code_model={sut_model}",
        "--agent-kwarg", f"max_turns={os.environ.get('MAX_TURNS', '8')}",
        "--agent-kwarg", f"max_grace_turns={os.environ.get('MAX_GRACE_TURNS', '2')}",
        "--agent-kwarg", f"max_consecutive_noops={os.environ.get('MAX_CONSECUTIVE_NOOPS', '1')}",
                "--agent-kwarg", f"user_timeout_sec={os.environ.get('USER_TIMEOUT_SEC', '180')}",
                "--agent-kwarg", f"code_timeout_sec={os.environ.get('CODE_TIMEOUT_SEC', '600')}"]
        if os.environ.get("CODE_AGENT_REPO_ROOT"):
            cmd += ["--agent-kwarg", f"repo_root={os.environ['CODE_AGENT_REPO_ROOT']}"]
        if required_user_model_for_agent or "REQUIRED_USER_MODEL" in os.environ:
            cmd += ["--agent-kwarg", f"required_user_model={required_user_model_for_agent}",
                    "--agent-kwarg", f"user_model_retries={os.environ.get('USER_MODEL_RETRIES', '3')}",
                    "--agent-kwarg", f"strict_user_model={os.environ.get('STRICT_USER_MODEL', '1')}"]
        if persona_rendered:
            template = write_persona_prompt_template(job_name, persona_rendered)
            cmd += ["--agent-kwarg", f"prompt_template_path={template}"]
        if persona_json_path:
            cmd += ["--agent-kwarg", f"persona_json_path={persona_json_path}"]
        for k, v in sut_env.items():
            cmd += ["--agent-env", f"{k}={v}"]
        if user_backend_for_agent.lower().replace("_", "-") in {"claude", "claude-code"}:
            cmd += ["--agent-env", f"ANTHROPIC_AUTH_TOKEN={token}",
                    "--agent-env", f"ANTHROPIC_BASE_URL={capi_base_url}"]
        cmd += ["--agent-env", f"GH_TOKEN={token}",
                "--agent-env", f"COPILOT_GITHUB_TOKEN={token}",
                "--agent-env", f"GITHUB_TOKEN={token}"]
    else:
        cmd += ["--agent", "claude-code", "--model", model_id]
        if persona_sp:
            cmd += ["--agent-kwarg", f"append_system_prompt={persona_sp}"]
        # The DRIVER (claude-code playing the persona) always needs these: it runs INSIDE
        # the container and doesn't inherit the host's ANTHROPIC_BASE_URL — without it it
        # hits api.anthropic.com with a gho_ token. GH_TOKEN lets the persona install/auth
        # whatever SUT CLI it shells out to.
        driver_env = {
            "ANTHROPIC_AUTH_TOKEN": token,
            "ANTHROPIC_BASE_URL": capi_base_url,
            "GH_TOKEN": token,
        }
        # The SUT's own env (copilot: COPILOT_*; claude-code: a separate ANTHROPIC_* set
        # the persona uses when it invokes the SUT binary). Merged on top.
        for k, v in {**driver_env, **sut_env}.items():
            cmd += ["--agent-env", f"{k}={v}"]

    # echo the command with the token masked + the long system prompt elided
    shown = " ".join(cmd).replace(token, "<gho_token>")
    if persona_sp:
        import re
        shown = re.sub(r"append_system_prompt=\S.*?(?=( --|$))",
                       f"append_system_prompt=<persona {len(persona_sp)} chars>", shown)
        shown = re.sub(r"prompt_template_path=\S+",
                       "prompt_template_path=<persona prompt template>", shown)
    print("+ " + shown)

    rc = subprocess.run(cmd, env=proc_env).returncode

    # Snapshot task + env + injected persona into each trial dir for the viewer.
    if job_dir.is_dir():
        snapshot_tasks(job_dir, task_dir, persona_rendered, persona_json, render_args)
        n_model_calls = snapshot_copilot_model_calls(job_dir)
        if n_model_calls:
            print(f"  recorded Copilot code-model calls: {n_model_calls}")

    # Auto-render the HTML viewer (one page per case + a linked overview). VIZ=0 to skip.
    if os.environ.get("VIZ", "1") != "0" and agent != "oracle":
        print("\n===== visualize =====")
        viz = subprocess.run([PYBIN, f"{HERE}/viz_case.py", str(job_dir)],
                             text=True, capture_output=True)
        lines = [ln for ln in (viz.stdout + viz.stderr).splitlines()
                 if any(k in ln for k in ("case html", "overview", "open"))]
        print("\n".join(lines) if lines else "  (viz skipped/failed)")

    print(f"\n===== done. this run's job dir: {job_dir} =====")
    print(f"  result   : {job_dir}/result.json")
    print(f"  overview : {job_dir}/case-viz.html  (per-case html in each case subdir)")
    print(f"  view all : {HARBOR_BIN} view {JOBS_DIR}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

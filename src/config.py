"""Configuration: model id, paths, and agent backend selection.

No MODEL_PROFILES / proxy machinery — each agent uses its own native backend:
  - claude_code: real Anthropic Sonnet via ANTHROPIC_API_KEY → api.anthropic.com
  - copilot:     GitHub Copilot's native backend (its own auth in ~/.copilot)
"""
from __future__ import annotations

import os
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCE_ROOT = PROJECT_ROOT / "_reference"

# SWE-bench task data (Harbor-format task.toml dirs). Resolution order:
#   1. $SWEBENCH_DATA_DIR if set
#   2. _reference/data/benchmarks/swebench (if it was carried over)
#   3. ../adk-measurement/data/benchmarks/swebench (ADK's prepared 589 tasks)
# If none exist, the loader falls back to the HuggingFace dataset.
def _resolve_harbor_dir() -> Path:
    env = os.environ.get("SWEBENCH_DATA_DIR")
    if env:
        return Path(env)
    candidates = [
        REFERENCE_ROOT / "data" / "benchmarks" / "swebench",
        PROJECT_ROOT.parent / "adk-measurement" / "data" / "benchmarks" / "swebench",
    ]
    for c in candidates:
        if c.exists() and any(c.iterdir()):
            return c
    return candidates[0]  # nonexistent → loader falls back to HuggingFace


HARBOR_DIR = _resolve_harbor_dir()

# Output root. Layout (model-first, then agent; copilot has a variant layer, claude-code doesn't):
#   data/<model_profile>/claude-code/swebench/...
#   data/<model_profile>/copilot/<variant>/swebench/...
# e.g. data/haiku-4-5/...  data/sonnet-4-6/...  — set by MODEL_PROFILE, no CC_DATA_DIR needed.
DATA_DIR = Path(os.environ.get("CC_DATA_DIR", str(PROJECT_ROOT / "data")))

# Copilot source variants live here, one folder per variant (folder name = variant).
#   copilot-mirrors/default/   <- current mirror-main source
#   copilot-mirrors/<other>/   <- future variants
COPILOT_MIRRORS_DIR = Path(
    os.environ.get("CC_COPILOT_MIRRORS_DIR", str(PROJECT_ROOT / "copilot-mirrors"))
)
COPILOT_VARIANT = os.environ.get("CC_COPILOT_VARIANT", "default")

# Scratch dir for repo clones + per-task workdirs.
TEMP_DIR = Path(os.environ.get("CC_TEMP_DIR", str(PROJECT_ROOT / "tmp")))
TEMP_DIR.mkdir(parents=True, exist_ok=True, mode=0o777)

# Shared cache of cloned upstream repos (reused across tasks of the same repo).
REPOS_CACHE = Path(os.environ.get("CC_REPOS_CACHE", str(TEMP_DIR / "repos_cache")))

# ── Backend: GitHub Copilot API (CAPI) ───────────────────────────────────
# Both CLIs hit GitHub Copilot's API (api.githubcopilot.com), authenticated with
# a single GitHub Copilot OAuth token (gho_...). This runs the SAME Claude model
# for both agents — a fair head-to-head — and needs no Anthropic key.
#
# Verified: POST https://api.githubcopilot.com/v1/messages with
#   Authorization: Bearer <gho_ token> + anthropic-version: 2023-06-01
# returns 200 with a Claude response and a `copilot_usage` block. No special
# CAPI headers (Copilot-Integration-Id / Editor-Version) are required.
CAPI_BASE_URL = os.environ.get("CC_CAPI_BASE_URL", "https://api.githubcopilot.com")

# Per-task token-measuring proxy. When on, a host-side Anthropic passthrough sits
# between each CLI and CAPI and records the REAL input/cached/output tokens off
# the response usage (the only place Copilot's input/cache tokens exist — its CLI
# never surfaces them). Both CLIs are pointed at it (claude_code: ANTHROPIC_BASE_URL,
# copilot: COPILOT_API_URL). See src/runners/capi_proxy.py. Default on.
CAPI_PROXY_ENABLED = os.environ.get("CC_CAPI_PROXY", "1") not in ("0", "", "false", "False")

# Agent environment. When on (default), the agent runs INSIDE the official swebench
# per-instance eval image — repo already at /testbed with the conda `testbed` env +
# deps installed (the Harbor / SWE-agent style). This avoids the bare-clone mode
# where the agent burns turns installing pytest/deps before it can even run tests.
# The from-source CLI is layered onto the eval image on demand (see
# src/swebench/agent_image.py). Set CC_AGENT_IN_EVAL_IMAGE=0 for the old bare-clone
# mode (lightweight agent image + host-mounted git clone).
AGENT_IN_EVAL_IMAGE = os.environ.get("CC_AGENT_IN_EVAL_IMAGE", "1") not in ("0", "", "false", "False")
# Where the repo lives inside the swebench eval image, and that image's prepared
# conda env bin (so `python`/`pytest` resolve to the dep-installed testbed env).
TESTBED_DIR = os.environ.get("CC_TESTBED_DIR", "/testbed")
TESTBED_BIN = os.environ.get("CC_TESTBED_BIN", "/opt/miniconda3/envs/testbed/bin")

# Claude model. The two CLIs use DIFFERENT id formats for the same model:
#   claude_code (Anthropic API style): hyphenated   -> claude-haiku-4-5
#   copilot CLI (its own catalog):     dotted        -> claude-haiku-4.5
# CC_MODEL_ID is the canonical hyphenated form; copilot_model_id() converts it.
#
# Verified available via CAPI:
#   claude-haiku-4-5 ($1/$5), claude-sonnet-4-6 ($3/$15), claude-opus-4-6 ($5/$25).
# (haiku 4.6 is NOT available.) Default: haiku 4.5 (cheapest).
MODEL_ID = os.environ.get("CC_MODEL_ID", "claude-haiku-4-5")

# Short tag recorded inside results.json.
MODEL_PROFILE = os.environ.get("CC_MODEL_PROFILE", "haiku-4-5")


def copilot_model_id() -> str:
    """Copilot CLI's dotted model id for MODEL_ID (e.g. claude-haiku-4-5 -> claude-haiku-4.5).

    Converts the version's major-minor hyphen to a dot: claude-<family>-<maj>-<min> ->
    claude-<family>-<maj>.<min>. Override entirely with CC_COPILOT_MODEL_ID.
    """
    override = os.environ.get("CC_COPILOT_MODEL_ID")
    if override:
        return override
    import re
    return re.sub(r"^(claude-[a-z]+-\d+)-(\d+)$", r"\1.\2", MODEL_ID)


def copilot_token() -> str:
    """GitHub Copilot OAuth token (gho_...) for CAPI auth.

    Resolved from CC_GITHUB_COPILOT_TOKEN / GITHUB_COPILOT_TOKEN, else read from
    the ADK-measurement .env (CC_ADK_ENV, default ../adk-measurement/.env).
    """
    tok = os.environ.get("CC_GITHUB_COPILOT_TOKEN") or os.environ.get("GITHUB_COPILOT_TOKEN")
    if tok:
        return tok
    adk_env = Path(os.environ.get(
        "CC_ADK_ENV", str(PROJECT_ROOT.parent / "adk-measurement" / ".env")))
    if adk_env.exists():
        for line in adk_env.read_text().splitlines():
            if line.startswith("GITHUB_COPILOT_TOKEN="):
                val = line.split("=", 1)[1].strip()
                if val:
                    return val
    raise RuntimeError(
        "No GitHub Copilot token found. Set CC_GITHUB_COPILOT_TOKEN (or "
        "GITHUB_COPILOT_TOKEN), or ensure adk-measurement/.env has "
        "GITHUB_COPILOT_TOKEN=gho_...  (override path with CC_ADK_ENV)."
    )


def _adk_env_get(key: str) -> str:
    """Read KEY=... from the adk-measurement .env (same file copilot_token uses)."""
    adk_env = Path(os.environ.get(
        "CC_ADK_ENV", str(PROJECT_ROOT.parent / "adk-measurement" / ".env")))
    if adk_env.exists():
        for line in adk_env.read_text().splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


# ── Azure OpenAI backend (GPT-5.x via the v1 Responses API, Bearer auth) ──
# Probed against the adk Azure resource: the `/openai/v1` endpoint serves the
# NATIVE Responses API and accepts `Authorization: Bearer <key>`, so codex
# direct-connects — no proxy, no api-key/format translation. Endpoint + key
# reuse adk-measurement/.env (ADK_BASE_URL / ADK_API_KEY); override with CC_AZURE_*.
# The model id is the Azure *deployment* name (e.g. gpt-5.4, gpt-5; set to
# gpt-5.5 once that deployment exists on the resource).
AZURE_BASE_URL = (os.environ.get("CC_AZURE_BASE_URL") or _adk_env_get("ADK_BASE_URL")
                  or "https://YOUR_ENDPOINT.openai.azure.com/openai/v1")
# Azure deployment name. Target is gpt-5.5; until that deployment exists on the
# resource it returns 404 DeploymentNotFound (gpt-5.4 / gpt-5 are deployed today).
AZURE_MODEL = os.environ.get("CC_AZURE_MODEL", "gpt-5.5")


def azure_api_key() -> str:
    """Azure OpenAI API key (sent as Bearer). CC_AZURE_API_KEY or adk ADK_API_KEY."""
    key = os.environ.get("CC_AZURE_API_KEY") or _adk_env_get("ADK_API_KEY")
    if not key:
        raise RuntimeError(
            "No Azure API key. Set CC_AZURE_API_KEY, or ensure adk-measurement/.env "
            "has ADK_API_KEY= (override path with CC_ADK_ENV).")
    return key


# ── Timeouts / concurrency defaults ──────────────────────────────────────
TASK_TIMEOUT = int(os.environ.get("CC_TASK_TIMEOUT", "1200"))   # per-task agent timeout (s)
EVAL_TIMEOUT = int(os.environ.get("CC_EVAL_TIMEOUT", "1800"))   # swebench harness per-instance (s)
TASK_WORKERS = int(os.environ.get("CC_TASK_WORKERS", "1"))      # parallel tasks (keep low: real $)

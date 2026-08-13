#!/usr/bin/env bash
# Run Harbor's Computer-1 (computer-use / GUI) agent against CAPI, on a LOCAL
# docker desktop — no use.computer cloud, no money, no extra account.
#
# Why this works (all verified, see src/harbor/probe_capi_cua.py):
#   * CAPI (api.githubcopilot.com) forwards Anthropic's native computer-use tool
#     with the same gho_ token used by every other runner here. opus-4.8 uses the
#     new protocol (computer_20251124); haiku/sonnet-4.5 use the legacy one
#     (computer_20250124). Computer-1 picks the right one from the model name.
#   * Computer-1 is an in-process BaseAgent that drives the desktop purely through
#     BaseEnvironment.exec: at session start it shells out Xvfb / startxfce4 /
#     x11vnc / chromium and screenshots with `import`+`cwebp`. So a plain docker
#     task whose image ships that toolchain is all it needs (see
#     hello-gui/environment/Dockerfile). It is NOT tied to the use_computer env.
#
# REQUIRES the LATEST harbor (0.15.0), installed isolated so it doesn't disturb
# the repo's openhands_env harbor 0.4.0:  /home/jintao/harbor-latest
#
# Usage:
#   src/harbor/run_gui.sh                 # opus-4.8 GUI agent on CAPI
#   MODEL=claude-haiku-4.5 src/harbor/run_gui.sh
#   AGENT=oracle src/harbor/run_gui.sh    # smoke-test env+verifier only
set -euo pipefail
cd "$(dirname "$0")/../../.."   # repo root (so `python -m src.config` works); this file is src/harbor/

# The decoupled GUI / computer-use engine — the sibling of run_persona.sh (the CLI engine).
# Same src/harbor/ home, same data/ output. src/harbor/ is only the template.
# default GUI task is the engine's own sample under gui-tasks/; override via TASK_DIR.
TASK_DIR="${TASK_DIR:-UserSimulation/src/harbor/gui-tasks/hello-gui}"
JOBS_DIR="UserSimulation/data/jobs"

PYBIN="${PYBIN:-/home/jintao/.pyenv/versions/3.12.3/bin/python}"
# Computer-1 lives in the LATEST harbor (0.15.0), separate from the CLI runner's 0.4.0.
HARBOR_BIN="${CC_HARBOR_BIN:-/home/jintao/harbor-latest/bin/harbor}"

AGENT="${AGENT:-computer-1}"
MODEL_ID="${MODEL:-claude-opus-4.8}"   # CAPI speaks dotted ids; opus-4.8 => new CUA protocol
WORKERS="${WORKERS:-1}"

# Same credential path as every other runner. Auto-resolve CC_ADK_ENV first (like the CLI engine),
# so the gho_ token is found without a manual export.
read -r CAPI_BASE_URL TOKEN < <("$PYBIN" - <<'PY'
import sys, importlib.util as u
sys.path.insert(0, "UserSimulation")
try:
    s = u.spec_from_file_location("tg", "UserSimulation/src/scripts/task-gen.py")
    m = u.module_from_spec(s); s.loader.exec_module(m); m.ensure_adk_env()
except Exception:
    pass
from src.config import CAPI_BASE_URL, copilot_token
print(CAPI_BASE_URL, copilot_token())
PY
)
if [ -z "${TOKEN:-}" ] || [ "${TOKEN:0:4}" != "gho_" ]; then
  echo "ERROR: could not resolve a gho_ Copilot token from src.config" >&2
  exit 1
fi

echo "===== $(date -u) gui-agent (Computer-1 on CAPI, local docker desktop) ====="
echo "  agent  : $AGENT"
echo "  model  : $MODEL_ID"
echo "  CAPI   : $CAPI_BASE_URL"
echo "  token  : ${TOKEN:0:7}...(${#TOKEN} chars)"
echo "  harbor : $($HARBOR_BIN --version 2>/dev/null || echo '?')"
echo

cmd=("$HARBOR_BIN" run
     --path "$TASK_DIR"
     --jobs-dir "$JOBS_DIR"
     --job-name "gui-$(date -u +%Y%m%dT%H%M%SZ)"
     --n-concurrent "$WORKERS"
     --yes)

# Computer-1's anthropic provider builds Anthropic() with no args -> it reads
# ANTHROPIC_BASE_URL + ANTHROPIC_AUTH_TOKEN from the env. Export on the harbor
# process (in-process agent inherits it) AND pass via --agent-env to be safe.
export ANTHROPIC_BASE_URL="$CAPI_BASE_URL"
export ANTHROPIC_AUTH_TOKEN="$TOKEN"
unset ANTHROPIC_API_KEY || true   # don't let an x-api-key shadow the Bearer token

if [ "$AGENT" = "oracle" ] || [ "$AGENT" = "nop" ]; then
  cmd+=(--agent "$AGENT")        # env build + verifier only, no model/GUI cost
else
  cmd+=(--agent "$AGENT" --model "$MODEL_ID")
  # FORCE the native Anthropic provider. Otherwise Computer-1 infers the flavor
  # via litellm.get_llm_provider("claude-opus-4.8"), which doesn't recognize the
  # bare (unprefixed) CAPI model id and falls back to the generic litellm harness
  # -> "LLM Provider NOT provided". provider=anthropic uses the first-party
  # anthropic SDK, which builds Anthropic() reading ANTHROPIC_BASE_URL/AUTH_TOKEN.
  cmd+=(--ak "provider=anthropic")
  cmd+=(--agent-env "ANTHROPIC_BASE_URL=$CAPI_BASE_URL")
  cmd+=(--agent-env "ANTHROPIC_AUTH_TOKEN=$TOKEN")
fi

echo "+ ${cmd[*]}" | sed "s/$TOKEN/<gho_token>/g"
"${cmd[@]}"

echo
echo "===== done. results under $JOBS_DIR/ ====="
echo "Watch trajectories:  $HARBOR_BIN view $JOBS_DIR"

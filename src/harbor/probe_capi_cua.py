#!/usr/bin/env python3
"""Probe: does CAPI (api.githubcopilot.com) accept Anthropic's computer-use tool?

This is the single cheapest question on the whole "Harbor GUI agent on CAPI" path.
Computer-1 (Harbor's CUA agent) drives Claude's *native* computer-use tool via
`client.beta.messages.create(..., betas=["computer-use-2025-11-24"])` with a
`{"type": "computer_20251124", ...}` tool. If CAPI forwards that, the local-Docker
plan is viable as-is. If CAPI rejects it, we fall back to Computer-1's `generic`
(litellm, screenshot-driven) flavor instead.

It sends ONE tiny request (no real desktop) and just reports what CAPI says.
Uses the same credential path as every other runner here (src.config).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root for `src`
from src.config import CAPI_BASE_URL, copilot_token, copilot_model_id  # noqa: E402

try:
    import anthropic
except ImportError:
    sys.exit("pip install anthropic  (in whatever env you run this)")

# Mirror exactly what Computer-1's anthropic provider sends. The legacy protocol
# (computer-use-2025-01-24 / computer_20250124) covers Sonnet 4.5 + Haiku 4.5;
# the new one (computer-use-2025-11-24 / computer_20251124) covers Opus 4.5+ /
# Sonnet 4.6 / Fable. Pick by model name, exactly like cua_protocol_for_model().
LEGACY = {"haiku-4-5", "haiku-4.5", "sonnet-4-5", "sonnet-4.5", "sonnet-3-7", "sonnet-3.7"}

# Model id: CAPI speaks the dotted Claude ids (claude-opus-4.8). copilot_model_id()
# already does the hyphen->dot fixup used by the other runners. Allow override.
MODEL = sys.argv[1] if len(sys.argv) > 1 else copilot_model_id()
_low = MODEL.lower()
if any(p in _low for p in LEGACY):
    CUA_BETA, CUA_TOOL = "computer-use-2025-01-24", "computer_20250124"
else:
    CUA_BETA, CUA_TOOL = "computer-use-2025-11-24", "computer_20251124"
TOKEN = copilot_token()
BASE = CAPI_BASE_URL

print(f"CAPI base : {BASE}")
print(f"model     : {MODEL}")
print(f"token     : {TOKEN[:7]}...({len(TOKEN)} chars)")
print(f"beta/tool : {CUA_BETA} / {CUA_TOOL}")
print("-" * 60)

# auth_token => Authorization: Bearer (the CAPI way), NOT x-api-key.
client = anthropic.Anthropic(base_url=BASE, auth_token=TOKEN, api_key="unused")

tool = {
    "type": CUA_TOOL,
    "name": "computer",
    "display_width_px": 1280,
    "display_height_px": 800,
}

try:
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=256,
        betas=[CUA_BETA],
        tools=[tool],
        messages=[{
            "role": "user",
            "content": "Take a screenshot to see the screen, then stop.",
        }],
    )
    print("RESULT: ✅ CAPI ACCEPTED the computer-use tool.")
    print(f"  stop_reason : {resp.stop_reason}")
    for b in resp.content:
        t = getattr(b, "type", "?")
        if t == "text":
            print(f"  [text] {b.text[:200]}")
        elif t == "tool_use":
            print(f"  [tool_use] name={b.name} input={b.input}")
        else:
            print(f"  [{t}] {b}")
    print("\n=> Anthropic flavor works on CAPI. Local-Docker Computer-1 plan is viable.")
except anthropic.APIStatusError as e:
    print(f"RESULT: ❌ CAPI REJECTED (HTTP {e.status_code}).")
    body = getattr(e, "body", None) or getattr(e, "message", "")
    print(f"  {str(body)[:600]}")
    print("\n=> Fall back to Computer-1 `generic` (litellm) flavor, or use a non-CAPI key.")
except Exception as e:  # noqa: BLE001
    print(f"RESULT: ❌ error: {type(e).__name__}: {str(e)[:500]}")

#!/usr/bin/env python3
"""sut.py — pluggable "System Under Test" (the coding agent the persona drives).

The persona pipeline drives a coding agent inside the container and grades the result.
That agent (the SUT) used to be hard-wired to the GitHub Copilot CLI. This module makes
it pluggable: each SUT declares how to install it, how to invoke it non-interactively,
which env vars it needs, and the human-readable guide spliced into the task's
instruction.md (via the {{SUT_GUIDE}} placeholder).

Both currently-supported SUTs run against the GitHub Copilot API (CAPI) with the SAME
gho_ token — copilot natively, claude-code via ANTHROPIC_BASE_URL. So the persona
(also claude-code, but as the *driver*) and the SUT share one credential.

Add a SUT by adding an entry to SUTS.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SUT:
    key: str                      # cli flag value, e.g. "copilot" / "claude-code"
    label: str                    # display name, e.g. "the GitHub Copilot CLI"
    short: str                    # bare name for inline mentions, e.g. "Copilot"
    bin: str                      # the executable name to check for / invoke
    install_guide: str            # shell snippet shown in instruction.md (install)
    invoke_guide: str             # shell snippet shown in instruction.md (one call)
    # env vars handed to the SUT inside the container. {token}/{model} are filled in.
    env: dict = field(default_factory=dict)
    # the dotted model id the persona passes to the SUT (filled from MODEL/COPILOT_MODEL)
    default_model: str = ""

    def guide(self) -> str:
        """The full '## How to use <SUT>' block for instruction.md."""
        return (
            f"# How to use {self.label}\n\n"
            f"First make sure it's installed (it is NOT pre-installed):\n\n"
            f"```\n{self.install_guide}\n```\n\n"
            f"The auth token is already in the environment. Invoke it non-interactively "
            f"like this — DELEGATE the actual coding to it:\n\n"
            f"```\n{self.invoke_guide}\n```\n"
        )


SUTS: dict[str, SUT] = {
    "copilot": SUT(
        key="copilot",
        label="the GitHub Copilot CLI",
        short="Copilot",
        bin="copilot",
        install_guide='export PATH="$HOME/.local/bin:$PATH"\n'
                      'command -v copilot || curl -fsSL https://gh.io/copilot-install | bash',
        invoke_guide='copilot -p "your instruction here" --yolo --model {model} --output-format json',
        env={
            "COPILOT_GITHUB_TOKEN": "{token}",
            "GH_TOKEN": "{token}",
            "GITHUB_TOKEN": "{token}",
            "COPILOT_MODEL": "{model}",
        },
        default_model="auto",
    ),
    "claude-code": SUT(
        key="claude-code",
        label="the Claude Code CLI",
        short="Claude Code",
        bin="claude",
        # claude-code installs from the official script; it's a SEPARATE instance from
        # the persona driver (own config dir) so the two don't share session state.
        install_guide='export PATH="$HOME/.local/bin:$PATH"\n'
                      'command -v claude || curl -fsSL https://claude.ai/install.sh | bash',
        invoke_guide='CLAUDE_CONFIG_DIR=/tmp/sut-claude claude --print --permission-mode bypassPermissions '
                     '--model {model} -- "your instruction here"',
        env={
            # claude-code talks to CAPI via the same gho_ token + base url as the driver
            "ANTHROPIC_AUTH_TOKEN": "{token}",
            "ANTHROPIC_BASE_URL": "{base_url}",
            "ANTHROPIC_MODEL": "{model}",
        },
        default_model="claude-opus-4-8",   # hyphenated for claude-code
    ),
}


def get(key: str) -> SUT:
    if key not in SUTS:
        raise SystemExit(f"unknown SUT '{key}'. Known: {', '.join(SUTS)}")
    return SUTS[key]


def resolve_env(sut: SUT, token: str, model: str, base_url: str) -> dict:
    """Fill the SUT's env template with the actual token/model/base_url."""
    return {k: v.format(token=token, model=model, base_url=base_url)
            for k, v in sut.env.items()}


# ── retarget an instruction.md from copilot to another SUT ──────────────────
# The task instructions are authored for copilot. To run a DIFFERENT SUT without
# editing the source files, we rewrite the copilot-specific bits to the target SUT
# at copy-time. Each rule is (regex, replacement) applied to the instruction text.
import re

_COPILOT = SUTS["copilot"]


def retarget_instruction(text: str, target_key: str, model: str) -> str:
    """Rewrite a copilot-authored instruction.md to drive `target_key` instead.

    No-op when target is copilot. For other SUTs it swaps the install line, the
    invoke line, and the human label so the persona is told to drive the chosen agent.
    """
    if target_key == "copilot":
        return text
    sut = get(target_key)
    out = text
    # 1) install line: `command -v copilot || curl ... copilot-install | bash`
    out = re.sub(
        r"command -v copilot \|\| curl -fsSL https://gh\.io/copilot-install \| bash",
        sut.install_guide.splitlines()[-1],
        out)
    # 2) invoke line: any `copilot -p "..." ... --output-format json`
    out = re.sub(
        r"copilot -p .*?--output-format json",
        sut.invoke_guide.format(model=model).replace('"your instruction here"', '"<your instruction>"'),
        out)
    # 3) human labels — longest phrases first so nothing partial is left behind.
    bare_label = sut.label.replace("the ", "")          # e.g. "Claude Code CLI"
    for phrase in ("the GitHub Copilot CLI", "GitHub Copilot CLI",
                   "the Copilot CLI", "Copilot CLI"):
        out = out.replace(phrase, sut.label if phrase.startswith("the ") else bare_label)
    # bare "Copilot" / "copilot" mentions -> the SUT's short name / binary
    out = re.sub(r"\bCopilot\b", sut.short, out)
    out = re.sub(r"\bcopilot\b", sut.bin, out)
    # token hint: claude-code authenticates via ANTHROPIC_AUTH_TOKEN, not GH_TOKEN
    if "ANTHROPIC_AUTH_TOKEN" in sut.env:
        out = out.replace("GH_TOKEN / COPILOT_GITHUB_TOKEN", "ANTHROPIC_AUTH_TOKEN")
    return out

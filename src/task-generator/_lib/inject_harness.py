#!/usr/bin/env python3
"""inject_harness.py — bind a task to a SCENARIO (how the agent invokes the tool), the same way
inject_persona.py binds it to a persona.

The insight: a Harbor task is three parts, and only one is scenario-specific:
  - environment  (Dockerfile, /app code/repo)          — scenario-independent  ✅ reused as-is
  - grading      (test.sh / rubric / the /app artifact) — scenario-independent  ✅ reused as-is
  - instruction "how to use the tool" block             — THE only CLI-vs-GUI difference

So the same task runs in BOTH scenarios; we just swap that one block:
  - CLI harness — run `copilot -p ... --yolo` directly in the task's shell (the current behavior).
  - GUI harness — the Computer-1 agent operates a desktop: open VSCode, run the SAME copilot CLI
                  in VSCode's integrated terminal, and save the result to the SAME /app file the
                  grader reads. The system-under-test is still the copilot CLI — only now it's
                  driven through the GUI, which is exactly the "use the coding-agent CLI inside
                  VSCode" test.

Tasks made by the factory contain a recognizable "Use the Copilot CLI in the shell … ```bash …```"
block (gen_task.py's COPILOT_BLOCK; the build_*.py skills emit the same shape). This script finds
that block and replaces it with the chosen harness. It writes a populated COPY (like
inject_persona.py), leaving the template reusable. It composes with inject_persona.py — run either
order; each only touches its own placeholder/block.

Usage:
    # default: emit the GUI variant of a (already persona-injected) task
    python3 src/task-generator/_lib/inject_harness.py --task task/.../<case>__skeptic01 --harness gui
    python3 src/task-generator/_lib/inject_harness.py --task task/.../<case> --harness cli   # explicit CLI
    python3 src/task-generator/_lib/inject_harness.py --task ... --harness gui --out /tmp/trial
"""
import argparse
import re
import shutil
from pathlib import Path

# Optional explicit placeholder (future tasks may carry {{HARNESS}} directly).
PLACEHOLDER = "{{HARNESS}}"

# The stable anchor across ALL builders is the fenced ```bash …``` block that runs `copilot -p`.
# The surrounding prose ("Use the Copilot CLI…") varies wildly and is sometimes indented, so we
# anchor on the code block itself: a fenced bash block (optionally indented) containing `copilot -p`.
# We capture the block's leading indentation so the replacement keeps the same indent.
_CLI_BLOCK_RE = re.compile(
    r"(?P<indent>[ \t]*)```bash\n(?P<body>(?:[^\n]*\n)*?[^\n]*\bcopilot -p\b(?:[^\n]*\n)*?)(?P=indent)```",
)

# Each harness contributes (a) the bash-block body that REPLACES the matched copilot block, and
# (b) a one-line note prepended to it. The actual copilot command line from the original task is
# PRESERVED (we keep its `copilot -p "..."` so the task-specific prompt survives) — the GUI harness
# only wraps it with "do this inside VS Code's terminal". This keeps the SUT identical (copilot CLI)
# and the task's own instruction to copilot intact across scenarios.
CLI_NOTE = "Use the **Copilot CLI** in the shell (do NOT write the code yourself):"
GUI_NOTE = ("You are operating a **desktop**, not a bare shell. Open **VS Code** (taskbar, or "
            "`code /app`), open its **integrated terminal** (Ctrl+`), and run the Copilot CLI "
            "there — then save the deliverable to the same `/app` path the task asks for:")

HARNESSES = {"cli": CLI_NOTE, "gui": GUI_NOTE}


def _swap(m: re.Match, harness: str) -> str:
    """Rebuild the matched copilot block under the chosen harness, preserving indent + the
    original copilot command line(s) so the task-specific prompt survives."""
    indent = m.group("indent")
    body = m.group("body")
    note = HARNESSES[harness]
    note_lines = "\n".join(indent + ln for ln in note.split("\n"))
    return f"{note_lines}\n{indent}```bash\n{body}{indent}```"


def render(text: str, harness: str) -> tuple[str, bool]:
    """Return (new_text, changed). Prefer an explicit {{HARNESS}} placeholder; else rewrite the
    copilot bash block under the chosen harness; else leave unchanged (caller decides)."""
    if PLACEHOLDER in text:
        return text.replace(PLACEHOLDER, HARNESSES[harness]), True
    new, n = _CLI_BLOCK_RE.subn(lambda m: _swap(m, harness), text)
    return new, n > 0


def inject(task_dir: Path, harness: str, out_dir: Path | None) -> Path:
    if harness not in HARNESSES:
        raise ValueError(f"unknown harness {harness!r}; choose from {sorted(HARNESSES)}")
    instr = task_dir / "instruction.md"
    if not instr.exists():
        raise FileNotFoundError(f"no instruction.md under {task_dir}")

    out_dir = out_dir or (task_dir.parent / f"{task_dir.name}__{harness}")
    if out_dir.resolve() == task_dir.resolve():
        raise ValueError("refusing to overwrite the template in place; use a separate --out")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(task_dir, out_dir)

    out_instr = out_dir / "instruction.md"
    new_text, changed = render(out_instr.read_text(), harness)
    if not changed:
        raise ValueError(
            f"{instr} has no {{HARNESS}} placeholder and no recognizable Copilot-CLI block to swap "
            f"— can't bind a harness. (Is this a factory-made task?)")
    out_instr.write_text(new_text)

    # keep the dataset member name unique per harness so Harbor trials don't collide
    toml_path = out_dir / "task.toml"
    if toml_path.exists():
        lines = toml_path.read_text().splitlines()
        for i, ln in enumerate(lines):
            if ln.startswith("name = "):
                base = ln.split('"')[1]
                lines[i] = f'name = "{base}__{harness}"'
                break
        toml_path.write_text("\n".join(lines) + "\n")

    print(f"[inject_harness] {harness} -> {out_dir}")
    return out_dir


def main():
    ap = argparse.ArgumentParser(description="bind a task to a scenario harness (cli|gui) by swapping its tool-call block")
    ap.add_argument("--task", required=True, help="template task dir (factory-made, or already persona-injected)")
    ap.add_argument("--harness", default="gui", choices=sorted(HARNESSES), help="which scenario (default: gui)")
    ap.add_argument("--out", default=None, help="output dir (default: <task>__<harness> next to the task)")
    args = ap.parse_args()
    inject(Path(args.task), args.harness, Path(args.out) if args.out else None)


if __name__ == "__main__":
    main()

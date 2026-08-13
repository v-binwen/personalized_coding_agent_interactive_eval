#!/usr/bin/env python3
"""Inject the 🧬 Schema tab into an already-built data/viz/index.html in place.

The other tabs (Personas / Task library / Eval) are inlined from sub-pages that are
gitignored build artifacts and whose source data (task/, data/jobs/) isn't present in
every checkout — so a full `build_index.py --build` would regenerate them empty and
clobber the committed snapshot. This adds ONLY the schema pane to the existing file,
reusing build_index's own extract()/_scope_css() so styling/isolation match exactly.

Idempotent: re-running does nothing if the schema tab is already present.

Usage: python3 src/viz/inject_schema_tab.py [--index data/viz/index.html]
"""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

LIB = Path(__file__).resolve().parent
REPO_ROOT = LIB.parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, LIB / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=str(REPO_ROOT / "data" / "viz" / "index.html"))
    ap.add_argument("--schema", default=str(REPO_ROOT / "data" / "viz" / "schema.html"))
    args = ap.parse_args()

    bi = _load("build_index")
    bs = _load("build_schema")

    index_path = Path(args.index)
    schema_path = Path(args.schema)

    # (re)generate the schema sub-page so its content is fresh.
    bs.render(schema_path.resolve())

    txt = index_path.read_text(encoding="utf-8")
    if 'data-tab="tab-schema"' in txt:
        print("[inject] schema tab already present — nothing to do.")
        return 0

    css, body = bi.extract(schema_path)
    scoped_css = "/* ===== schema.html ===== */\n" + bi._scope_css(css, "#tab-schema")
    # PersonaSchema is the leftmost tab and the default-active pane; demote Personas.
    tab_btn = ('<button class="tab on" data-tab="tab-schema" '
               'data-desc="The persona attribute schema: every dimension, its candidate values, scope, and meaning.">'
               '🧬 PersonaSchema</button>')
    section = f'<section id="tab-schema" class="tabpane on">{body}</section>'

    # 1) tab button: prepend before the Personas button, and clear its active state.
    anchor_btn = '<button class="tab on" data-tab="tab-personas"'
    assert anchor_btn in txt, "could not find Personas tab button anchor"
    txt = txt.replace(anchor_btn, tab_btn + '<button class="tab" data-tab="tab-personas"', 1)

    # 2) CSS: before the closing </style>.
    txt = txt.replace("</style></head><body>", scoped_css + "\n</style></head><body>", 1)

    # 3) pane: before the personas section, and clear its active state.
    anchor_sec = '<section id="tab-personas" class="tabpane on">'
    assert anchor_sec in txt, "could not find Personas section anchor"
    txt = txt.replace(anchor_sec, section + '<section id="tab-personas" class="tabpane">', 1)

    index_path.write_text(txt, encoding="utf-8")
    kb = index_path.stat().st_size // 1024
    print(f"[inject] schema tab added -> {index_path} ({kb:,} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

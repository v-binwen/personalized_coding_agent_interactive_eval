#!/usr/bin/env bash
set -euo pipefail

python3 - <<'PY'
from pathlib import Path

path = Path("/app/sympy/crypto/crypto.py")
text = path.read_text()
text = text.replace('    "----": "1",\n', '    ".----": "1",\n')
path.write_text(text)
PY

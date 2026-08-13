#!/usr/bin/env bash
set -euo pipefail

ROOT="${1:-data/swebench_verified_raw_images.txt}"
OUT_DIR="${2:-data/swebench_verified_image_pull}"
PARALLEL="${PARALLEL:-1}"

mkdir -p "$OUT_DIR"
: > "$OUT_DIR/success.txt"
: > "$OUT_DIR/failed.tsv"

pull_one() {
  local image="$1"
  local safe
  safe="$(printf '%s' "$image" | tr '/:' '__')"
  local log="$OUT_DIR/$safe.log"

  if docker image inspect "$image" >/dev/null 2>&1; then
    printf '%s\n' "$image" >> "$OUT_DIR/success.txt"
    return 0
  fi

  if docker pull "$image" >"$log" 2>&1; then
    printf '%s\n' "$image" >> "$OUT_DIR/success.txt"
    return 0
  fi

  printf '%s\t%s\n' "$image" "$log" >> "$OUT_DIR/failed.tsv"
  return 0
}

export OUT_DIR
export -f pull_one

if [[ "$PARALLEL" == "1" ]]; then
  while IFS= read -r image; do
    [[ -n "$image" ]] || continue
    pull_one "$image"
  done < "$ROOT"
else
  grep -v '^[[:space:]]*$' "$ROOT" | xargs -n 1 -P "$PARALLEL" bash -lc 'pull_one "$0"'
fi

sort -u "$OUT_DIR/success.txt" -o "$OUT_DIR/success.txt"
sort -u "$OUT_DIR/failed.tsv" -o "$OUT_DIR/failed.tsv"

printf 'success=%s failed=%s\n' \
  "$(wc -l < "$OUT_DIR/success.txt" | tr -d ' ')" \
  "$(wc -l < "$OUT_DIR/failed.tsv" | tr -d ' ')"

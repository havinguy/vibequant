#!/usr/bin/env bash
# vibequant generic data-leak checks. Contains no private strings; safe for CI and every clone.
#
# Usage:
#   scripts/check_generic.sh FILE...          check these paths (pre-commit passes staged files)
#   scripts/check_generic.sh --all            check every tracked file (CI)
#   scripts/check_generic.sh --paths-only     read paths from stdin, path rules only (prepublish_scan.sh)
#
# Rules (any hit exits 1):
#   G1  nothing under private/ (gitignored; this also catches `git add -f`)
#   G2  no directory named data/ at any depth
#   G3  no directory whose name starts with "raw" or "prices", or contains a "raw"/"prices" token
#       separated by _ - . (e.g. raw/, raw_kbs/, snapshots_raw/, vn30-prices/). Directory segments are
#       matched, not substrings: src/vibequant/drawdown.py is NOT blocked.
#   G4  no .csv/.parquet/.xlsx/.tar.gz/.zip file over 200 KB (size of the file as checked); under
#       src/vibequant/reference/ (shipped HOSE reference data) the cap is 1 MB instead
# Paths under src/vibequant/reference/ are exempt from G3 (the raw/prices directory-name rule) only;
# G1, G2 and the 1 MB cap of G4 still apply there (Harry, 2026-12-11).

cd "$(git rev-parse --show-toplevel)" || exit 2

LIMIT=204800  # 200 KB
LIMIT_REF=1048576  # 1 MB, for files under src/vibequant/reference/
paths_only=0
blocked=0

check_path() {
  local path=$1 lower dir s size rest limit=$LIMIT in_ref=0
  local -a segs
  lower=$(printf '%s' "$path" | tr '[:upper:]' '[:lower:]')

  case "$lower" in
    private/*)
      echo "BLOCKED [G1 private/ is never tracked]: $path" >&2
      blocked=1
      return
      ;;
  esac

  # Split the directory part into segments with plain string operations. (A here-string needs a temp
  # file; if that fails, the directory rules would silently pass.)
  dir=$(dirname "$lower")
  segs=()
  if [ "$dir" != "." ]; then
    rest="$dir/"
    while [ -n "$rest" ]; do
      segs+=("${rest%%/*}")
      rest=${rest#*/}
    done
  fi

  for s in "${segs[@]}"; do
    if [ "$s" = "data" ]; then
      echo "BLOCKED [G2 data/ directory]: $path" >&2
      blocked=1
      break
    fi
  done

  case "$lower" in
    src/vibequant/reference/*) in_ref=1; limit=$LIMIT_REF ;;
  esac

  if [ "$in_ref" -eq 0 ] && [ "${#segs[@]}" -gt 0 ]; then
    for s in "${segs[@]}"; do
      case "$s" in
        raw* | prices* | *_raw | *-raw | *.raw | *_raw_* | *-raw-* | *.raw.* | \
        *_prices | *-prices | *.prices | *_prices_* | *-prices-* | *.prices.*)
          echo "BLOCKED [G3 raw/prices directory '$s']: $path" >&2
          blocked=1
          break
          ;;
      esac
    done
  fi

  if [ "$paths_only" -eq 0 ]; then
    case "$lower" in
      *.csv | *.parquet | *.xlsx | *.tar.gz | *.zip)
        if [ -f "$path" ]; then
          size=$(wc -c < "$path" | tr -d ' ')
          if [ "$size" -gt "$limit" ]; then
            echo "BLOCKED [G4 data file $size bytes > $limit]: $path" >&2
            blocked=1
          fi
        fi
        ;;
    esac
  fi
}

case "${1:-}" in
  --all)
    while IFS= read -r -d '' p; do check_path "$p"; done < <(git ls-files -z)
    ;;
  --paths-only)
    paths_only=1
    while IFS= read -r p; do [ -n "$p" ] && check_path "$p"; done
    ;;
  *)
    for p in "$@"; do check_path "$p"; done
    ;;
esac

if [ "$blocked" -ne 0 ]; then
  echo "vibequant generic data-leak check FAILED. See CLAUDE.md (Data-leak guard)." >&2
  exit 1
fi
exit 0

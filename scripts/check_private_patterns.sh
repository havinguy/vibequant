#!/usr/bin/env bash
# vibequant private-pattern check (local only). Contains no private strings itself: every pattern comes
# from private/leak_patterns.txt, which is gitignored. On a clone without that file the check is skipped.
#
# Usage: scripts/check_private_patterns.sh FILE...   (pre-commit passes the staged files)
#
# Pattern file format: one extended regex per line, matched CASE-SENSITIVELY, so identifiers are blocked
# while generic lower-case phrases are not; blank lines and lines starting with # are ignored. A line
# starting with "@names " holds a pattern that CLAUDE.md may contain (its house rules must name the
# forbidden sources); every other pattern applies to every file.

cd "$(git rev-parse --show-toplevel)" || exit 2
PF="private/leak_patterns.txt"

if [ ! -f "$PF" ]; then
  echo "private-pattern check skipped: $PF not found (normal on clones without private/)" >&2
  exit 0
fi

all_patterns=$(grep -vE '^[[:space:]]*(#|$)' "$PF" | sed -E 's/^@names[[:space:]]+//')
strict_patterns=$(grep -vE '^[[:space:]]*(#|$)' "$PF" | grep -vE '^@names[[:space:]]')

blocked=0
for path in "$@"; do
  [ -f "$path" ] || continue
  if [ "$path" = "CLAUDE.md" ]; then pats=$strict_patterns; else pats=$all_patterns; fi
  [ -n "$pats" ] || continue
  if grep -qE -f <(printf '%s\n' "$pats") -- "$path"; then
    echo "BLOCKED [P1 matches a pattern in $PF]: $path" >&2
    blocked=1
  fi
done

if [ "$blocked" -ne 0 ]; then
  echo "vibequant private-pattern check FAILED. Matched text is not printed; see $PF." >&2
  exit 1
fi
exit 0

#!/usr/bin/env bash
# vibequant pre-publication scan. Must exit 0 before this repo is ever made public.
#
# Usage: scripts/prepublish_scan.sh [--show]
#   --show   also print the matching history lines (local terminal only; never paste them anywhere public)
#
# Exit codes: 0 clean, 1 at least one hit, 2 cannot run (e.g. private/leak_patterns.txt missing).
#
# What it scans (every ref: branches, tags, stash):
#   S1  every pattern in private/leak_patterns.txt (case-sensitive) against `git log --all -p --text` (all diffs and
#       commit messages). "@names " patterns may appear in CLAUDE.md (same rule as the local hook), so for
#       those the CLAUDE.md diffs are excluded; commit messages are always scanned.
#   S2  the generic path rules (scripts/check_generic.sh G1-G3) against every path in every commit's tree.
#   S3  the generic size rule (G4: 200 KB; 1 MB under src/vibequant/reference/) against every data-file blob
#       ever committed.
#   S4  author and committer addresses of every commit in every ref: each must be a GitHub noreply address
#       (name@users.noreply.github.com or noreply@github.com). Any other address is a hit unless the commit's full
#       hash is listed in scripts/accepted_author_emails.txt (Harry's decision, 2026-12-15, for seven existing
#       merge commits). The hit line names the commit and the field, never the address (use --show locally).

cd "$(git rev-parse --show-toplevel)" || exit 2
PF="private/leak_patterns.txt"
LIMIT=204800
LIMIT_REF=1048576
show=0
[ "${1:-}" = "--show" ] && show=1

if [ ! -f "$PF" ]; then
  echo "cannot run: $PF not found. The scan needs the private patterns." >&2
  exit 2
fi

hits=0

# S1: private patterns against the full history
lineno=0
while IFS= read -r line; do
  lineno=$((lineno + 1))
  case "$line" in
    '' | \#*) continue ;;
  esac
  if [ "${line#@names }" != "$line" ]; then
    pat=${line#@names }
    n_diff=$(git log --all -p --text --format= -- . ':(exclude)CLAUDE.md' | grep -cE -e "$pat")
    n_msg=$(git log --all --format=%B | grep -cE -e "$pat")
    n=$((n_diff + n_msg))
    scope="history outside CLAUDE.md + commit messages"
  else
    pat=$line
    n=$(git log --all -p --text | grep -cE -e "$pat")
    scope="full history"
  fi
  if [ "$n" -gt 0 ]; then
    echo "HIT [S1] pattern on line $lineno of $PF: $n matching line(s) in $scope" >&2
    hits=$((hits + 1))
    if [ "$show" -eq 1 ]; then
      for c in $(git rev-list --all); do
        if [ "$scope" = "full history" ]; then
          git show --text --format='%B' "$c"
        else
          git show --text --format='%B' "$c" -- . ':(exclude)CLAUDE.md'
        fi | grep -E -e "$pat" | sed "s/^/  ${c:0:7}: /" >&2
      done
    fi
  fi
done < "$PF"

# S2: generic path rules against every path in every commit
if ! git rev-list --all | while IFS= read -r c; do git ls-tree -r --name-only "$c"; done | sort -u \
    | bash scripts/check_generic.sh --paths-only; then
  echo "HIT [S2] a path in history breaks a generic rule (see BLOCKED lines above)" >&2
  hits=$((hits + 1))
fi

# S3: generic size rule against every data-file blob in history
big=$(git rev-list --objects --all \
  | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' \
  | awk -v lim="$LIMIT" -v limref="$LIMIT_REF" '$1 == "blob" {
      path = substr($0, index($0, $3)); p = tolower(path)
      if (p ~ /\.(csv|parquet|xlsx|zip)$/ || p ~ /\.tar\.gz$/) {
        cap = (p ~ /^src\/vibequant\/reference\//) ? limref : lim
        if ($2 > cap) print $2 " bytes (cap " cap "): " path
      }
    }')
if [ -n "$big" ]; then
  echo "HIT [S3] data file(s) over their size cap in history:" >&2
  printf '%s\n' "$big" >&2
  hits=$((hits + 1))
fi

# S4: author / committer addresses must be GitHub noreply addresses (or an accepted commit)
ACCEPT="scripts/accepted_author_emails.txt"
accepted=""
[ -f "$ACCEPT" ] && accepted=$(grep -E '^[0-9a-f]{40}( |$)' "$ACCEPT" | cut -d' ' -f1)
email_hits=0
while IFS='|' read -r sha ae ce; do
  for field in author committer; do
    if [ "$field" = author ]; then e=$ae; else e=$ce; fi
    e=$(printf '%s' "$e" | tr '[:upper:]' '[:lower:]')
    case "$e" in
      *@users.noreply.github.com | noreply@github.com) continue ;;
    esac
    if printf '%s\n' "$accepted" | grep -qx -- "$sha"; then continue; fi
    echo "HIT [S4] commit ${sha:0:7}: $field address is not a GitHub noreply address" >&2
    [ "$show" -eq 1 ] && echo "  ${sha:0:7}: $field = $e" >&2
    email_hits=$((email_hits + 1))
  done
done <<EOF
$(git log --all --format='%H|%ae|%ce')
EOF
if [ "$email_hits" -gt 0 ]; then
  hits=$((hits + 1))
fi

if [ "$hits" -ne 0 ]; then
  echo "prepublish scan FAILED: $hits check(s) with hits. Do not publish." >&2
  exit 1
fi
echo "prepublish scan passed: no private pattern, path, size or author-address hit in any ref's history."
exit 0

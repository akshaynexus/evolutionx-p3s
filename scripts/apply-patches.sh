#!/usr/bin/env bash
#
# The optional third column limits a patch to one build profile.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

source "$SCRIPT_DIR/branch-config.sh"

if [ ! -d "$EVO_ROOT/.repo" ]; then
  echo "ERROR: Evolution X tree not found at $EVO_ROOT (set EVO_ROOT=...)" >&2
  exit 1
fi

echo "=== Applying $EVO_BRANCH patches to $EVO_ROOT ==="
while read -r proj patch branch; do
  [ -z "$proj" ] && continue
  if [[ -n "$branch" && "$branch" != "$EVO_BRANCH" ]]; then
    continue
  fi
  patch_file="$REPO_ROOT/project-patches/$patch"
  target_dir="$EVO_ROOT/$proj"
  if [ ! -d "$target_dir" ]; then
    echo "ERROR: Missing checkout $target_dir" >&2
    exit 1
  fi
  if git -C "$target_dir" apply --reverse --check "$patch_file" >/dev/null 2>&1; then
    echo "SKIP (already applied / merged upstream): $proj <- $patch"
  elif git -C "$target_dir" apply --check "$patch_file" >/dev/null 2>&1; then
    git -C "$target_dir" apply "$patch_file"
    echo "APPLIED: $proj <- $patch"
  else
    echo "ERROR: Patch $patch does not apply cleanly in $proj" >&2
    git -C "$target_dir" status -s >&2
    exit 1
  fi
done < "$REPO_ROOT/project-patches/project-map.txt"

# The RIL wrapper in p3s-volte.patch needs the Samsung library under a new name.
if [[ "$EVO_BRANCH" == cnb ]]; then
  python3 -I "$SCRIPT_DIR/prepare-ril-blob.py" "$EVO_ROOT"
fi

echo "Done."

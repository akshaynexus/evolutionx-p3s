#!/usr/bin/env bash
#
# Idempotently apply pending upstream Evolution X ROM patches onto an Evolution X
# cnb tree synced from https://github.com/EvolutionXS21UE.
#
# All device, common, kernel, hardware, sepolicy, and vendor changes now live as
# proper git commits in the EvolutionXS21UE/* repositories (branch: cnb).
# Pass --legacy only if applying archived bring-up patches against raw upstream bases.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
LEGACY=0
if [ "${1:-}" = "--legacy" ]; then
  LEGACY=1
fi

if [ -z "${EVO_ROOT:-}" ]; then
  if [ -d /mnt/disks/build/evox-cnb ]; then
    EVO_ROOT="/mnt/disks/build/evox-cnb"
  else
    EVO_ROOT="${HOME}/builds/evox-cnb"
  fi
fi

if [ ! -d "$EVO_ROOT/.repo" ]; then
  echo "ERROR: Evolution X tree not found at $EVO_ROOT (set EVO_ROOT=...)" >&2
  exit 1
fi

apply_one() {
  local proj="$1" patch="$2"
  local patch_file="$REPO_ROOT/project-patches/$patch"
  local target_dir="$EVO_ROOT/$proj"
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
}

if [ "$LEGACY" -eq 1 ]; then
  echo "=== Applying legacy full bring-up patches to $EVO_ROOT ==="
  while read -r proj patch; do
    [ -z "$proj" ] && continue
    apply_one "$proj" "$patch"
  done < "$REPO_ROOT/project-patches/project-map.txt"

  echo "=== Copying legacy curated extra-files ==="
  cp -f "$REPO_ROOT/extra-files/p3s-configs/audio/mixer_gains.xml" \
        "$EVO_ROOT/device/samsung/p3s/configs/audio/mixer_gains.xml"
  mkdir -p "$EVO_ROOT/device/samsung/p3s/overlay/packages/apps/Settings/res/values"
  cp -f "$REPO_ROOT/extra-files/p3s-overlays/packages/apps/Settings/res/values/evolution_strings.xml" \
        "$EVO_ROOT/device/samsung/p3s/overlay/packages/apps/Settings/res/values/evolution_strings.xml"
  rm -rf "$EVO_ROOT/hardware/samsung_slsi-linaro/exynos/epic"
  cp -a "$REPO_ROOT/extra-files/epic" "$EVO_ROOT/hardware/samsung_slsi-linaro/exynos/epic"
else
  echo "=== Applying pending upstream Evolution X PR patches to $EVO_ROOT ==="
  apply_one "frameworks/base" "frameworks_base.patch"
  apply_one "frameworks/opt/telephony" "frameworks_opt_telephony.patch"
fi

echo "Done."

#!/usr/bin/env bash
#
# Sync Evolution X Android 17 (cnb) + pinned Samsung Galaxy S21 Ultra (p3s) manifests.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -z "${EVO_ROOT:-}" ]; then
  if [ -d /mnt/disks/build ]; then
    EVO_ROOT="/mnt/disks/build/evox-cnb"
  else
    EVO_ROOT="${HOME}/builds/evox-cnb"
  fi
fi

NET_JOBS="${NET_JOBS:-4}"
CHECKOUT_JOBS="${JOBS:-$(nproc --all)}"

export PATH="$HOME/.local/bin:$PATH"
mkdir -p "$EVO_ROOT"
cd "$EVO_ROOT"

if [ ! -d .repo/manifests ]; then
  repo init -u https://github.com/Evolution-X/manifest -b cnb --git-lfs --depth=1 --no-repo-verify
fi

mkdir -p .repo/local_manifests
cp -f "$REPO_ROOT/manifests/roomservice.xml" .repo/local_manifests/roomservice.xml

# Limit concurrent network fetches to avoid android.googlesource.com HTTP 429
# anonymous quota limits while keeping local checkouts parallelized.
repo sync -c --jobs-network="$NET_JOBS" --jobs-checkout="$CHECKOUT_JOBS" \
  --retry-fetches=5 --force-sync --no-clone-bundle --no-tags

# repo sync does not initialize git submodules; PhhIms needs rnnoise + webrtc-aec3.
if [ -d "$EVO_ROOT/packages/apps/PhhIms/.git" ]; then
  git -C "$EVO_ROOT/packages/apps/PhhIms" submodule update --init --recursive
fi

#!/usr/bin/env bash
#
# Sync Evolution X Android 17 + the selected Samsung Galaxy S21 Ultra (p3s) manifests.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

source "$SCRIPT_DIR/branch-config.sh"

NET_JOBS="${NET_JOBS:-4}"
CHECKOUT_JOBS="${JOBS:-$(nproc --all)}"

export PATH="$HOME/.local/bin:$PATH"
mkdir -p "$EVO_ROOT"
cd "$EVO_ROOT"

init_args=()
sync_args=()
if [ "$EVO_BRANCH" = cnb-q2 ]; then
  init_args+=(--manifest-upstream-branch refs/heads/cnb-q2)
  sync_args+=(--no-manifest-update)
fi
if [ ! -d .repo/manifests ]; then
  repo init -u https://github.com/Evolution-X/manifest -b "$MANIFEST_REVISION" \
    "${init_args[@]}" --git-lfs --depth=1 --no-repo-verify
fi

mkdir -p .repo/local_manifests
if [ "$EVO_BRANCH" = cnb-q2 ]; then
  cp "$REPO_ROOT/manifests/cnb-q2-pins.xml" .repo/local_manifests/
fi
cp "$REPO_ROOT/manifests/$ROOMSERVICE" .repo/local_manifests/roomservice.xml

# Limit concurrent network fetches to avoid android.googlesource.com HTTP 429
# anonymous quota limits while keeping local checkouts parallelized.
repo sync -c "${sync_args[@]}" --jobs-network="$NET_JOBS" --jobs-checkout="$CHECKOUT_JOBS" \
  --retry-fetches=5 --force-sync --no-clone-bundle --no-tags

# repo sync does not initialize git submodules; PhhIms needs rnnoise + webrtc-aec3.
git -C packages/apps/PhhIms submodule update --init --recursive

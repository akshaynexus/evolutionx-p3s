#!/usr/bin/env bash
# Shared by the sync, patch, extraction and build entry points.
EVO_BRANCH="${EVO_BRANCH:-cnb}"
case "$EVO_BRANCH" in
  cnb)
    MANIFEST_REVISION=cnb
    ROOMSERVICE=roomservice.xml
    TARGET_CONFIG=cp2a
    DIR_SUFFIX=
    ;;
  cnb-q2)
    MANIFEST_REVISION=196dcc31c83f8d9e3cb4aa937efb2a5de03702f7
    ROOMSERVICE=roomservice-cnb-q2.xml
    TARGET_CONFIG=cp4a
    DIR_SUFFIX=-q2
    ;;
  *)
    echo "ERROR: Unknown EVO_BRANCH '$EVO_BRANCH'. Choose cnb or cnb-q2." >&2
    exit 1
    ;;
esac

if [ -z "${BASE_DIR:-}" ]; then
  BASE_DIR="$HOME/builds"
  if [ -d /mnt/disks/build ]; then
    BASE_DIR=/mnt/disks/build
  fi
fi
EVO_ROOT="${EVO_ROOT:-$BASE_DIR/evox-$EVO_BRANCH}"
FW_DIR="${FW_DIR:-$BASE_DIR/p3s-firmware$DIR_SUFFIX}"
CCACHE_DISK="${CCACHE_DISK:-$BASE_DIR/evox-ccache$DIR_SUFFIX}"
CCACHE_RAM="/dev/shm/ccache$DIR_SUFFIX"
ARTIFACTS_DIR="${ARTIFACTS_DIR:-$BASE_DIR/evox-p3s-artifacts$DIR_SUFFIX}"
LUNCH_TARGET="${LUNCH_TARGET:-lineage_p3s-$TARGET_CONFIG-userdebug}"

# Detect a stale EVO_ROOT before copying manifests, applying patches or building.
if [ -e "$EVO_ROOT/.repo/manifests/.git" ]; then
  if [ "$EVO_BRANCH" = cnb-q2 ]; then
    current="$(git -C "$EVO_ROOT/.repo/manifests" rev-parse HEAD)"
  else
    current="$(git -C "$EVO_ROOT/.repo/manifests" config --local --get branch.default.merge || true)"
  fi
  if [ "${current#refs/heads/}" != "$MANIFEST_REVISION" ]; then
    echo "ERROR: $EVO_ROOT has manifest ${current:-unknown}, expected $MANIFEST_REVISION for $EVO_BRANCH. Use a separate EVO_ROOT." >&2
    exit 1
  fi
fi
if [ "$EVO_BRANCH" = cnb ] && [ -f "$EVO_ROOT/.repo/local_manifests/cnb-q2-pins.xml" ]; then
  echo "ERROR: $EVO_ROOT contains QPR2 pins. Use a separate EVO_ROOT for cnb." >&2
  exit 1
fi
release_file="$EVO_ROOT/vendor/lineage/vars/aosp_target_release"
if [ -f "$release_file" ] && ! grep -qx "aosp_target_release=$TARGET_CONFIG" "$release_file"; then
  echo "ERROR: $EVO_ROOT does not target $TARGET_CONFIG. Check EVO_BRANCH and EVO_ROOT." >&2
  exit 1
fi

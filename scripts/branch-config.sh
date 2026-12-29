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

EVO_VARIANT="${EVO_VARIANT:-p3s}"
case "$EVO_VARIANT" in
  p3s) MODEL=SM-G998B; VARIANT_SUFFIX= ;;
  p3sks)
    [[ $EVO_BRANCH == cnb ]] || { echo "p3sks requires the cnb device tree" >&2; exit 1; }
    MODEL=SM-G998N
    VARIANT_SUFFIX=-p3sks
    ;;
  *) echo "Unknown EVO_VARIANT '$EVO_VARIANT'. Choose p3s or p3sks." >&2; exit 1 ;;
esac
export EVO_BRANCH EVO_VARIANT
if [ -z "${BASE_DIR:-}" ]; then
  BASE_DIR="$HOME/builds"
  if [ -d /mnt/disks/build ]; then
    BASE_DIR=/mnt/disks/build
  fi
fi
EVO_ROOT="${EVO_ROOT:-$BASE_DIR/evox-$EVO_BRANCH}"
FW_DIR="${FW_DIR:-$BASE_DIR/p3s-firmware$DIR_SUFFIX$VARIANT_SUFFIX}"
CCACHE_RAM="/dev/shm/ccache$DIR_SUFFIX"
ARTIFACTS_DIR="${ARTIFACTS_DIR:-$BASE_DIR/evox-p3s-artifacts$DIR_SUFFIX$VARIANT_SUFFIX}"
LUNCH_TARGET="${LUNCH_TARGET:-lineage_${EVO_VARIANT}-$TARGET_CONFIG-userdebug}"
case "$LUNCH_TARGET" in
  "lineage_${EVO_VARIANT}-$TARGET_CONFIG-"userdebug|"lineage_${EVO_VARIANT}-$TARGET_CONFIG-"user|"lineage_${EVO_VARIANT}-$TARGET_CONFIG-"eng) ;;
  *) echo "$LUNCH_TARGET conflicts with $EVO_BRANCH / $EVO_VARIANT" >&2; exit 1 ;;
esac

# Both products install into target/product/p3s. Give them separate output
# roots, even when Android's shared output base points outside the checkout.
p3s_out=out
p3sks_out=out-p3sks
cache_base="$BASE_DIR"
if [[ -n ${OUT_DIR_COMMON_BASE:-} ]]; then
  cache_base="$(realpath -m -- "$OUT_DIR_COMMON_BASE")"
  p3s_out="$cache_base/$(basename -- "$EVO_ROOT")"
  p3sks_out="$p3s_out-p3sks"
elif [[ -L "$EVO_ROOT/out" ]]; then
  # A linked out/ usually puts the build on a faster disk. Preserve a
  # separately configured Korean tree, including a dangling symlink.
  linked_out="$(realpath -m -- "$EVO_ROOT/out")"
  if [[ ! -e "$EVO_ROOT/out-p3sks" && ! -L "$EVO_ROOT/out-p3sks" ]]; then
    p3sks_out="$linked_out-p3sks"
  fi
  if [[ -d "${linked_out%/*}/evox-ccache$DIR_SUFFIX" ]]; then
    cache_base="${linked_out%/*}"
  fi
fi
CCACHE_DISK="${CCACHE_DISK:-$cache_base/evox-ccache$DIR_SUFFIX}"
if [[ $EVO_VARIANT == p3sks ]]; then
  export OUT_DIR="${OUT_DIR:-$p3sks_out}"
  other_out="$p3s_out"
  other_local="$EVO_ROOT/out"
else
  export OUT_DIR="${OUT_DIR:-$p3s_out}"
  other_out="$p3sks_out"
  other_local="$EVO_ROOT/out-p3sks"
fi
output_root="$OUT_DIR"
[[ "$output_root" = /* ]] || output_root="$EVO_ROOT/$OUT_DIR"
OUT_PROD="$output_root/target/product/p3s"
resolved_output="$(realpath -m -- "$output_root")"
if [[ "$resolved_output" == "$(realpath -m -- "$EVO_ROOT")" || "$output_root" -ef "$EVO_ROOT" ]]; then
  echo "OUT_DIR must be separate from the Android source root" >&2
  exit 1
fi
variant_marker="$output_root/.evox-variant"
if [[ -e "$variant_marker" || -L "$variant_marker" ]]; then
  if [[ ! -f "$variant_marker" || -L "$variant_marker" || "$(<"$variant_marker")" != "$EVO_VARIANT" ]]; then
    echo "OUT_DIR belongs to another variant or has an invalid marker" >&2
    exit 1
  fi
fi
[[ "$other_out" = /* ]] || other_out="$EVO_ROOT/$other_out"
# A private mount namespace can keep Siso's relative out/ paths unchanged.
# Only accept that view if it maps the configured Korean tree onto out/ and
# exposes the actual international output on a separate read-only mount.
if [[ -n ${EVOX_PRIMARY_OUT_RO:-} ]]; then
  korean_out="$p3sks_out"
  [[ "$korean_out" = /* ]] || korean_out="$EVO_ROOT/$korean_out"
  if [[ $EVO_VARIANT != p3sks || $OUT_DIR != out || -n ${OUT_DIR_COMMON_BASE:-} ||
        ! "$output_root" -ef "$korean_out" || ! -d "$EVOX_PRIMARY_OUT_RO" ||
        ! -f "$variant_marker" ]] ||
     ! mountpoint -q "$resolved_output" ||
     ! findmnt -n -o VFS-OPTIONS -M "$EVOX_PRIMARY_OUT_RO" | grep -Eq '(^|,)ro(,|$)'; then
    echo "Invalid private Korean output mount" >&2
    exit 1
  fi
  other_out="$EVOX_PRIMARY_OUT_RO"
  other_local="$EVOX_PRIMARY_OUT_RO"
fi
for reserved in "$other_out" "$other_local"; do
  if [[ "$resolved_output" == "$(realpath -m -- "$reserved")" || "$output_root" -ef "$reserved" ||
        "$(realpath -m -- "$OUT_PROD")" == "$(realpath -m -- "$reserved/target/product/p3s")" ||
        "$OUT_PROD" -ef "$reserved/target/product/p3s" ]]; then
    echo "Use separate OUT_DIR paths for p3s and p3sks" >&2
    exit 1
  fi
done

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

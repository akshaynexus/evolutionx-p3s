#!/usr/bin/env bash
# Build SM-G998N with the same relative paths used by SM-G998B's Siso graph.
set -euo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
fail() { echo "Korean build: $*" >&2; exit 1; }
export EVO_VARIANT="${EVO_VARIANT:-p3sks}"
[[ $EVO_VARIANT == p3sks && -z ${EVOX_PRIMARY_OUT_RO:-}${OUT_DIR_COMMON_BASE:-} ]] ||
  fail "use the default cnb Korean output and an international out/ tree"
source "$script_dir/branch-config.sh"
export EVO_ROOT
primary="$(realpath -e -- "$EVO_ROOT/out")"
source_root="$(realpath -e -- "$EVO_ROOT")"
secondary="$resolved_output"
expected="$p3sks_out"
[[ "$expected" = /* ]] || expected="$EVO_ROOT/$expected"
[[ "$secondary" == "$(realpath -m -- "$expected")" && ! -L "$expected" ]] ||
  fail "refusing a custom or linked Korean tree"
[[ -d "$primary" && "$primary" != / && "$secondary/" != "$primary/"* &&
    "$primary/" != "$secondary/"* && "$source_root/" != "$primary/"* &&
    "$source_root/" != "$secondary/"* ]] ||
  fail "the source and output trees must be separate"
command -v bwrap >/dev/null || fail "bubblewrap is required for a private out/ mount"

# Lock the same file as soong_ui. Never seed from a changing build or modify
# an existing output directory. A failed reflink must not become a full copy.
seed_korean_output() (
  exec 8<"$primary/.lock"
  flock -n 8 || fail "the international output is busy"
  if [[ -f "$primary/.siso_lock" ]]; then
    exec 9<"$primary/.siso_lock"
    flock -n -s 9 || fail "Siso is still running"
  fi
  grep -qx "PREVIOUS_BUILD_CONFIG := lineage_p3s-${LUNCH_TARGET##*-}" \
    "$primary/target/product/p3s/previous_build_config.mk" ||
    fail "expected a matching international build"
  [[ -s "$primary/.siso_fs_state" && ! -L "$primary/.siso_fs_state" &&
     -s "$primary/.siso_deps" && ! -L "$primary/.siso_deps" &&
     -d "$primary/soong/.intermediates" && ! -L "$primary/soong/.intermediates" &&
     -d "$primary/host" && ! -L "$primary/host" ]] ||
    fail "missing international compiler outputs or Siso state"
  stage="$(mktemp -d -- "$secondary.seed.XXXXXXXX")"
  trap 'if [[ -d "$stage" ]]; then rm -r --one-file-system -- "$stage"; fi' EXIT
  mkdir -p "$stage/soong/.intermediates"
  copy_item() {
    local item="$1"
    if [[ -e "$primary/$item" && ! -L "$primary/$item" ]]; then
      cp -a --reflink=always -- "$primary/$item" "$stage/$item"
    fi
  }
  for item in .siso_fs_state .siso_fs_state.journal .siso_deps .siso_config \
      .siso_filegroups .module_paths host soong/thinlto-cache; do
    copy_item "$item"
  done
  # Leave target/, device, vendor, kernel and product-specific graphs out.
  for name in art bionic bootable build cts dalvik development external frameworks \
      hardware libcore libnativehelper lineage-sdk packages platform_testing \
      prebuilts sdk system test toolchain tools trusty; do
    copy_item "soong/.intermediates/$name"
  done
  printf 'p3sks\n' > "$stage/.evox-variant"
  mv -nT -- "$stage" "$secondary"
  [[ ! -e "$stage" ]] || fail "the Korean output appeared while seeding"
)

if [[ ! -e "$secondary" ]]; then
  echo "Seeding $secondary from shared Android compiler outputs"
  seed_korean_output
fi
[[ -d "$secondary" && -f "$secondary/.evox-variant" ]] ||
  fail "leaving the existing unmarked Korean output untouched"

# Preserve the original output for branch-config's inode checks. Neither
# the checkout's symlink nor the host's mount table changes.
saved="$(mktemp -d /tmp/evox-primary.XXXXXXXX)"
trap 'rmdir -- "$saved"' EXIT
export EVOX_PRIMARY_OUT_RO="$saved" OUT_DIR=out
# A plain root bind is nodev in a user namespace. Populate a private /dev so
# Git, the progress helper and build tools can still open /dev/null.
bwrap --die-with-parent --bind / / --dev /dev --ro-bind "$primary" "$saved" \
  --bind "$secondary" "$primary" --chdir "$EVO_ROOT" -- \
  bash "$script_dir/build.sh" "$@"

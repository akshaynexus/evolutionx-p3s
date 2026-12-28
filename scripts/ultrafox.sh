#!/usr/bin/env bash
# Optional build in a separate recovery checkout. No flashing or uploads.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
patches="$here/../recovery/ultrafox"
recipe_rev=33f190d14b1563170402dedf9bc87eb7b656b333
kernel=f1d46763cd43b0fc5547adcbb194d15b8596fb62e71b4b0cf8c8f2d03f36a4bf
die() { echo "Ultra Fox: $*" >&2; exit 1; }

[[ $# == 2 && -n "$2" ]] || die "Usage: $0 fetch|prepare|build|package /path/to/recovery-work"
step="$1"
workspace="$(realpath -m -- "$2")"
[[ "$workspace" =~ ^/[a-zA-Z0-9_./+-]+$ && "$workspace" != / ]] || die "Use a dedicated Linux path without spaces."
[[ $EUID != 0 ]] || die "Use an unprivileged account."
source "$here/branch-config.sh"
if [[ "$step" == build ]]; then
    source "$here/ak-progress.sh"
    evox_ak_build "Ultra Fox · $MODEL · $EVO_BRANCH" bash "$here/ultrafox.sh" "$@"
fi
recipe="$workspace/recipe"
work="$workspace/work"
src="$work/fox_12.1"
dev="$src/device/samsung/exynos2100"
verify="$work/inputs/recipe/scripts/verify.py"
export LC_ALL=C GIT_TERMINAL_PROMPT=0
export PATH="$HOME/.local/bin:$PATH"
export SYNC_JOBS="${SYNC_JOBS:-3}" BUILD_JOBS="${BUILD_JOBS:-4}"
[[ $BUILD_JOBS =~ ^[1-9][0-9]*$ && $SYNC_JOBS =~ ^[1-9][0-9]*$ ]] || die "Use positive job counts."

if [[ "$step" == fetch ]]; then
    # The upstream fetch step replaces repositories. Run it only inside a fresh workspace.
    [[ ! -e "$workspace" ]] || die "Select a new directory. The existing workspace was left alone."
    mkdir -p -- "$(dirname "$workspace")"
    mkdir -- "$workspace"
    git init -q "$recipe"
    git -C "$recipe" remote add origin https://github.com/Czekoloczek/orangefox-p3s-ci.git
    git -C "$recipe" fetch --depth=1 --no-tags origin "$recipe_rev"
    git -C "$recipe" checkout -q --detach "$recipe_rev"
fi

[[ "$(git -C "$recipe" rev-parse HEAD)" == "$recipe_rev" ]] || die "Unexpected recovery recipe."
git -C "$recipe" diff --quiet HEAD -- || die "Modified upstream recipe."
exec 9>"$workspace/.ultrafox.lock"
flock -n 9 || die "Another recovery step is using this workspace."
if [[ "$step" == fetch ]]; then
    exec bash "$recipe/scripts/build.sh" fetch "$work"
fi

[[ -d "$src/.repo" && -f "$work/checkout-revisions.xml" && -f "$dev/twrp_p3s.mk" ]] ||
    die "Incomplete recovery checkout. Read docs/ULTRAFOX.md."
[[ "$(git -C "$work/inputs/recipe" rev-parse HEAD)" == 7ff3313dcfdd81cd3303bce78d609a151e64f9e2 ]] ||
    die "Unexpected R13 source."
[[ "$(git -C "$src/.repo/manifests" rev-parse HEAD)" == 6dc117d9cbd08430daa16db2013560e1c4017fa8 ]] ||
    die "Unexpected TWRP platform."
if [[ "$step" == prepare ]]; then
    [[ ! -e "$src/bootable/recovery/p3s-crypto.hpp" && ! -e "$work/prepared" ]] ||
        die "This tree already has recovery changes. Do not reapply them."
    python3 "$verify" platform "$work/inputs/recipe/patches/platform-revisions.xml" "$work/checkout-revisions.xml"
    git -C "$dev" apply --check "$patches/device.patch"
    BUILD_ID=evolutionx MAINTAINER=EvolutionXS21UE bash "$recipe/scripts/build.sh" patch "$work"
    git -C "$dev" apply "$patches/device.patch"
    git -C "$src/bootable/recovery" apply "$patches/crypto.patch"
    touch "$work/prepared"
    exit 0
fi

[[ "$step" == build || "$step" == package ]] || die "Choose fetch, prepare, build or package."
[[ -f "$work/prepared" ]] || die "Run the prepare step first."
git -C "$dev" apply --reverse --check "$patches/device.patch"
git -C "$src/bootable/recovery" apply --reverse --check "$patches/crypto.patch"

# Separate Soong and Make outputs even though both products are called twrp_p3s.
export OUT_DIR="$src/out-$EVO_VARIANT"
image="$OUT_DIR/target/product/p3s/recovery.img"
if [[ "$step" == build ]]; then
    python3 "$here/ultrafox.py" configure "$work" "$EVO_VARIANT" --evo-root "$EVO_ROOT"
    export BUILD_HOSTNAME=build-host BUILD_USERNAME=android-build FOX_BUILD_DEVICE=p3s
    export ALLOW_MISSING_DEPENDENCIES=true OF_DISABLE_MIUI_SPECIFIC_FEATURES=1
    export OF_FORCE_PREBUILT_KERNEL=1 FOX_REMOVE_AAPT=1
    (
        cd "$src"
        # The OrangeFox setup script ends with an optional file check.
        set +eu
        source build/envsetup.sh
        lunch twrp_p3s-eng && mka -j"$BUILD_JOBS" recoveryimage
    )
fi
python3 "$verify" image "$image" "$kernel"
python3 "$recipe/scripts/check_image.py" "$image"
python3 "$here/ultrafox.py" package "$work" "$EVO_VARIANT" --evo-root "$EVO_ROOT"

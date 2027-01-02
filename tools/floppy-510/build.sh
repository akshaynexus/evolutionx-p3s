#!/usr/bin/env bash
# Opt-in build. The normal cnb checkout, signing flow and OTA feeds stay on 5.4.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
repo="$(cd "$here/../.." && pwd -P)"
EVO_ROOT="$(realpath -e "${EVO_ROOT:-$HOME/builds/evox-cnb}")"
export EVO_ROOT
out="$(realpath -m "${FLOPPY_OUT:-$repo/out/floppy-510}")"
src="$(realpath -m "${FLOPPY_SRC:-$out/kernel}")"
upstream=https://github.com/FlopKernel-Series/flop_exynos2100_kernel-5.10.git
pin=820a163c6d9ac8223102dd181a28e3dd77160890
patched=6df72dc0591065d17da20a7949d9ef9438771eb8
variant="${1:-kernel}"
case "$variant" in
    kernel) label='FloppyKernel · SM-G998B / SM-G998N · experimental/floppy-5.10' ;;
    p3s|p3sks) ;;
    *) echo "Usage: $0 [kernel|p3s|p3sks]" >&2; exit 2 ;;
esac
mkdir -p "$out"
if [[ $variant == kernel ]]; then
    source "$repo/scripts/ak-progress.sh"
    evox_ak_build "$label" bash "$here/build.sh" kernel
    exec 6>"$out/kernel.lock"
    flock -n 6 || { echo "Kernel build already running" >&2; exit 1; }
    if [[ ! -e "$src" && -z ${FLOPPY_SRC:-} ]]; then
        temp="$(mktemp -d "$out/checkout.XXXXXX")"
        git init -q "$temp"
        git -C "$temp" fetch --progress --depth=1 --no-tags "$upstream" "$pin"
        git -C "$temp" switch -q -c experimental/floppy-5.10 FETCH_HEAD
        git -C "$temp" apply --index --whitespace=error "$here/kernel.patch"
        [[ "$(git -C "$temp" write-tree)" == "$patched" ]]
        mv -nT "$temp" "$src"
        test ! -e "$temp"
    fi
fi
if [[ ! -d "$src/.git" || "$(git -C "$src" write-tree)" != "$patched" ]] ||
        ! git -C "$src" diff --quiet || [[ -n "$(git -C "$src" ls-files -o --exclude-standard)" ]]; then
    echo "Expected the pinned, patched FloppyKernel tree. Run $0 kernel with a fresh FLOPPY_OUT." >&2
    exit 1
fi
export FLOPPY_SRC="$src" FLOPPY_OUT="$out"
if [[ $variant != kernel ]]; then
    grep -Fxq "$patched" "$out/build/verified-tree"
    exec bash "$here/rom.sh" "$variant"
fi

mkdir -p "$out/build" "$out/tmp"
: > "$out/build/verified-tree"
python3 -B "$repo/tests/sae-offload.py" --floppy510 "$src"
python3 -B "$repo/tests/ssp-path.py" --floppy510 "$src"
python3 -B "$repo/tests/exynos-otg.py" --require-510 "$src"
python3 -B "$repo/tests/exynos-fingerprint.py" "$src" --reference "$EVO_ROOT/kernel/samsung/universal2100"
python3 -B "$repo/tests/exynos-resolution.py" --floppy510 "$src"
bwrap --unshare-all --die-with-parent --clearenv --setenv HOME /tmp --setenv PATH /usr/bin:/bin \
    --setenv JOBS "${JOBS:-12}" --ro-bind /usr /usr --symlink usr/bin /bin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind "$EVO_ROOT/prebuilts" /android/prebuilts \
    --ro-bind "$src" /kernel --ro-bind "$here" /tools --bind "$out/build" /build \
    --bind "$out/tmp" /tmp --chdir /build -- /bin/bash /tools/kernel.sh

host="$EVO_ROOT/prebuilts/kernel-build-tools/linux-x86"
python3 -B "$here/modules.py" "$out/build/obj" "$out/build" --depmod "$host/bin/depmod"
python3 -B "$here/boards.py" "$host/lib64/libfdt.so" "$out/build"
python3 -B "$EVO_ROOT/build/make/tools/extract_kernel.py" --input "$out/build/obj/arch/arm64/boot/Image" \
    --output-configs "$out/build/embedded.config" --output-release "$out/build/release.txt"
cmp "$out/build/obj/.config" "$out/build/embedded.config"
[[ "$(<"$out/build/obj/include/config/kernel.release")" == "$(<"$out/build/release.txt")" ]]
printf '%s\n' "$patched" > "$out/build/verified-tree"
echo "FloppyKernel 5.10 preflight passed"

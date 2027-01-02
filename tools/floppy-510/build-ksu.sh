#!/usr/bin/env bash
# Opt-in build of FloppyKernel 5.10 + official KernelSU Next v3.5.0 (non-legacy, UAPI 7).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
repo="$(cd "$here/../.." && pwd -P)"
EVO_ROOT="$(realpath -e "${EVO_ROOT:-$HOME/builds/evox-cnb}")"
export EVO_ROOT
out="$(realpath -m "${FLOPPY_KSU_OUT:-$repo/out/floppy-510-ksu}")"
base_src="$(realpath -e "${FLOPPY_SRC:?Set FLOPPY_SRC to the verified pinned 5.10 kernel checkout}")"
patched=2ea676cda682b8a675af14d0412483bae9f94af9
if [[ ! -d "$base_src/.git" || "$(git -C "$base_src" write-tree)" != "$patched" ]] ||
        ! git -C "$base_src" diff --quiet || [[ -n "$(git -C "$base_src" ls-files -o --exclude-standard)" ]]; then
    echo "Expected the pinned, patched FloppyKernel 5.10 tree at FLOPPY_SRC." >&2
    exit 1
fi
mkdir -p "$out"
source "$repo/scripts/ak-progress.sh"
evox_ak_build "FloppyKernel 5.10 + KernelSU Next v3.5.0 · SM-G998B + SM-G998N" bash "$here/build-ksu.sh"
exec 6>"$out/kernel.lock"
flock -n 6 || { echo "Kernel build already running" >&2; exit 1; }

src="$out/kernel-ksu"
rm -rf "$src" "$out/build" "$out/tmp"
mkdir -p "$src" "$out/build" "$out/tmp"
git -C "$base_src" archive "$patched" | tar -xf - -C "$src"
patch -d "$src" -p1 -s < "$here/ksu-next-v3.5.0.patch"

bwrap --unshare-all --die-with-parent --clearenv --setenv HOME /tmp --setenv PATH /usr/bin:/bin \
    --setenv JOBS "${JOBS:-12}" --ro-bind /usr /usr --symlink usr/bin /bin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind "$EVO_ROOT/prebuilts" /android/prebuilts \
    --ro-bind "$src" /kernel --ro-bind "$here" /tools --bind "$out/build" /build \
    --bind "$out/tmp" /tmp --chdir /build -- /bin/bash /tools/kernel-ksu.sh

host="$EVO_ROOT/prebuilts/kernel-build-tools/linux-x86"
python3 -B "$here/modules.py" "$out/build/obj" "$out/build" --depmod "$host/bin/depmod"
python3 -B "$here/boards.py" "$host/lib64/libfdt.so" "$out/build"
python3 -B "$EVO_ROOT/build/make/tools/extract_kernel.py" --input "$out/build/obj/arch/arm64/boot/Image" \
    --output-configs "$out/build/embedded.config" --output-release "$out/build/release.txt"
cmp "$out/build/obj/.config" "$out/build/embedded.config"
[[ "$(<"$out/build/obj/include/config/kernel.release")" == "$(<"$out/build/release.txt")" ]]
printf '%s\n' "$patched-ksu-v3.5.0" > "$out/build/verified-tree"
echo "FloppyKernel 5.10 + KernelSU Next v3.5.0 preflight passed"

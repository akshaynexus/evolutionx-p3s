#!/usr/bin/env bash
# Compile a private kernel in a disposable source snapshot. Never flash a phone.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
root="$(cd "$here/../.." && pwd -P)"
mode="${1:-driver}"
if [[ ${EVO_BRANCH:-cnb} != cnb ]] ||
   ! { [[ $# -le 1 && $mode =~ ^(driver|full)$ ]] || [[ $# == 2 && $mode == kernel && -n $2 ]]; }; then
    echo "Usage: EVO_ROOT=/path/to/evox-cnb bash tools/kernelsu-next/check.sh [driver|full|kernel NEW_DIR]" >&2
    exit 2
fi
if [[ $mode == kernel ]]; then
    [[ ! -e $2 && ! -L $2 ]] || { echo "Choose a fresh output directory" >&2; exit 1; }
    dest="$(realpath -m "$2")"
fi
source "$root/scripts/ak-progress.sh"
evox_ak_build "KernelSU Next · SM-G998B + SM-G998N · cnb host test" bash "$here/check.sh" "$@"
tree="$(realpath -e "${EVO_ROOT:?Set EVO_ROOT to the synced cnb source}")"
src="$tree/kernel/samsung/universal2100"
pin=c68cbe9c3fa4063340a2292309f7abaeeeadbeaa
vermagic="${KSU_VERMAGIC:-3203d47eb2ff}"
tools="$tree/prebuilts/kernel-build-tools/linux-x86"
sysroot="$tree/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/sysroot"
clang="$tree/prebuilts/clang/host/linux-x86/clang-r596125/bin"
export PATH="$clang:$tools/bin:$PATH:$HOME/.local/bin"
export PKG_CONFIG_LIBDIR="$tools/lib64/pkgconfig" LC_ALL=C
jobs="${JOBS:-$(nproc)}"
[[ "$jobs" =~ ^[1-9][0-9]*$ && -x "$clang/clang" && -d "$sysroot" && -f "$tools/lib64/libcrypto.so" ]] || {
    echo "Check JOBS and the pinned Android 17 host prebuilts." >&2
    exit 1
}
for tool in bc bison flex git make tar; do command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }; done
git -C "$src" cat-file -e "$pin^{commit}"
work="$(mktemp -d "$(realpath -e "${TMPDIR:-/tmp}")/evox-ksu.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
echo "=== Isolating pinned kernel sources ==="
mkdir "$work"/{src,obj,tmp}
export TMPDIR="$work/tmp" GIT_CEILING_DIRECTORIES="$work"
export KBUILD_BUILD_USER=build-user KBUILD_BUILD_HOST=build-host KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP="$(git -C "$src" log -1 --format=%cD "$pin")"
unset LOCALVERSION BRANCH KMI_GENERATION
# The vendored Kbuild can edit its source tree. Isolate it as well as O=.
git -C "$src" archive "$pin" | tar -xf - -C "$work/src"
# Already merged into c68cbe9c3; apply only when targeting an older kernel pin.
if ! grep -q 'KSU_VERSION_TAG_FALLBACK := v3.5.0-legacy' "$work/src/drivers/kernelsu/kernel/Kbuild"; then
    patch -d "$work/src" -p1 -s < "$here/ksu-next-v3.5.0-legacy.patch"
fi
# git archive omits the SCM metadata used in the release's module vermagic.
printf '%s\n' "-g${vermagic:0:12}" > "$work/src/.scmversion"
source_digest() (
    cd "$work/src"
    find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum
)
pristine="$(source_digest)"
cd "$work/obj"
kmake() {
    make -C "$work/src" O="$work/obj" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
        CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi- CLANG_TRIPLE=aarch64-linux-gnu- \
        HOSTCFLAGS="--sysroot=$sysroot -I$tools/include" \
        HOSTLDFLAGS="--sysroot=$sysroot -Wl,-rpath,$tools/lib64 -L$tools/lib64 -fuse-ld=lld --rtlib=compiler-rt" \
        -j"$jobs" "$@"
}

echo "=== Checking Exynos 2100 configuration ==="
kmake exynos2100-unified_defconfig
grep -q '^CONFIG_KSU.*=[my]$' .config && { echo "Unexpected root options in base configuration" >&2; exit 1; }
cp .config "$work/base.config"
echo "=== Checking KernelSU Next build options ==="
"$work/src/scripts/kconfig/merge_config.sh" -m -O "$PWD" "$work/base.config" "$here/ksu-next.config"
kmake olddefconfig
for option in KSU_NEXT KSU KSU_MANUAL_HOOK SECURITY_SELINUX MODVERSIONS CFI_CLANG; do
    grep -qx "CONFIG_$option=y" .config || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
if grep -E '^CONFIG_KSU_[A-Z0-9_]+=[ym]' .config | grep -vE 'CONFIG_KSU_(NEXT|MANUAL_HOOK)=y$'; then
    echo "Unexpected additional KernelSU option" >&2
    exit 1
fi
diff -u <(grep '^CONFIG_' "$work/base.config") <(grep '^CONFIG_' .config | grep -v '^CONFIG_KSU')
echo "=== Checking kernel headers and built-in driver ==="
kmake headers_install INSTALL_HDR_PATH="$PWD/usr"
kmake security/selinux/
kmake drivers/kernelsu/kernel/
test -s drivers/kernelsu/kernel/built-in.a
if [[ $mode != driver ]]; then
    echo "=== Building isolated Linux 5.4 for p3s and p3sks ==="
    kmake Image modules
    test -s arch/arm64/boot/Image
    echo "=== Verifying private kernel ==="
    grep -Eq 'kernelsu_init|ksu_handle_execve|ksu_is_manager' System.map
    grep -Fxq "5.4.305-Floppy-V--g${vermagic:0:12}" include/config/kernel.release
    test "$(find . -name '*.ko' -type f | wc -l)" -eq 284
    echo "e005857f12e5fb325aeb8806a59715d611434d5701c299b93eb065093f1129cc  Module.symvers" | sha256sum -c -
fi
[[ $(source_digest) == "$pristine" ]] || { echo "Kernel build modified its sources" >&2; exit 1; }
if [[ $mode == kernel ]]; then
    mkdir -m 700 -- "$dest"
    cp arch/arm64/boot/Image include/config/kernel.release Module.symvers .config "$work/base.config" "$dest/"
    (cd "$dest" && sha256sum Image kernel.release Module.symvers .config base.config > SHA256SUMS)
fi
echo "KernelSU Next $mode host check passed. No ROM or boot image was packaged."

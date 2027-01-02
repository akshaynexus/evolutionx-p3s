#!/usr/bin/env bash
# Run in the isolated build environment created by build-ksu.sh.
set -euo pipefail
umask 077
src=/kernel
out=/build/obj
host=/android/prebuilts/kernel-build-tools/linux-x86
sysroot=/android/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/sysroot
export ARCH=arm64 LLVM=1 LLVM_IAS=1
export PATH="/android/prebuilts/clang/host/linux-x86/clang-r596125/bin:$host/bin:/usr/bin:/bin:/android/prebuilts/build-tools/path/linux-x86"
export TMPDIR=/tmp KBUILD_BUILD_USER=evolutionx KBUILD_BUILD_HOST=p3s
export LC_ALL=C PKG_CONFIG_LIBDIR="$host/lib64/pkgconfig"
export PLATFORM_VERSION=12 ANDROID_MAJOR_VERSION=s TARGET_SOC=universal2100
mkdir -p "$out" /build/images
kernel_make() {
    make -C "$src" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CC=clang LOCALVERSION= \
        CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi- CLANG_TRIPLE=aarch64-linux-gnu- \
        HOSTCFLAGS="--sysroot=$sysroot -I$host/include" \
        HOSTLDFLAGS="--sysroot=$sysroot -Wl,-rpath,$host/lib64 -L$host/lib64 -fuse-ld=lld --rtlib=compiler-rt" \
        -j"${JOBS:-12}" "$@"
}
kernel_make vendor/exynos2100-perf_defconfig vendor/unified.config vendor/p3s.config
cp "$out/.config" /build/base.config
"$src/scripts/kconfig/merge_config.sh" -m -O "$out" /build/base.config /tools/ksu-next.config
kernel_make olddefconfig
for setting in DEFAULT_SUPPORT_AOSP FAKE_UNAME_NONE VMAP_STACK KFENCE DEBUG_LIST SCHED_DEBUG \
               DRM_SAMSUNG_DPU30_FBDEV FINGERPRINT_SECURE SECURITY_SELINUX USB_DWC3_DUAL_ROLE \
               PELT_UTIL_HALFLIFE_16 KPROBES KRETPROBES HAVE_SYSCALL_TRACEPOINTS OVERLAY_FS KSU_NEXT KSU; do
    grep -Fx "CONFIG_$setting=y" "$out/.config"
done
for setting in SYSVIPC DISABLE_LOCKSCREEN_USB_RESTRICTION SEC_FACTORY SECURITY_SELINUX_ALWAYS_PERMISSIVE \
               PELT_UTIL_HALFLIFE_32 KSU_DEBUG KSU_DISABLE_MANAGER KSU_DISABLE_POLICY KSU_SUSFS; do
    grep -Fx "# CONFIG_$setting is not set" "$out/.config"
done
if grep -E '^CONFIG_KSU_[A-Z0-9_]+=[ym]' "$out/.config" | grep -vE '^CONFIG_KSU_NEXT=y$'; then
    echo "Unexpected additional KernelSU option" >&2
    exit 1
fi
diff -u <(grep '^CONFIG_' /build/base.config) <(grep '^CONFIG_' "$out/.config" | grep -v '^CONFIG_KSU')
# Android's bionic defines sched_param and imports the exported sched_attr.
kernel_make headers
types="$out/usr/include/linux/sched/types.h"
grep -q '^struct sched_attr {' "$types"
if grep -q '^struct sched_param {' "$types"; then
    echo "The kernel headers conflict with bionic's sched_param" >&2
    exit 1
fi
kernel_make dtbs
dt="$out/arch/arm64/boot/dts/exynos"
test -s "$dt/exynos2100.dtb"
for model in p3s p3sks; do
    mkdtboimg cfg_create "/build/images/$model-dtbo.img" "$src/kernel_build/dtconfigs/$model.cfg" -d "$dt/p3s"
done
kernel_make Image modules
kernel_make INSTALL_MOD_PATH=/build/installed INSTALL_MOD_STRIP=1 modules_install
test -s "$out/arch/arm64/boot/Image"
grep -Eq 'kernelsu_init|ksu_is_manager' "$out/System.map"
for module in input/fingerprint/fp_qbt2000 usb/host/xhci-exynos usb/dwc3/dwc3-exynos-usb \
              net/wireless/broadcom/bcm4389/dhd_bcm4389 net/wireless/broadcom/bcmdhd4375/bcmdhd4375 \
              soc/samsung/exynos/exynos-ssp; do
    test -s "$out/drivers/$module.ko"
    test -s "/build/installed/lib/modules/$(cat "$out/include/config/kernel.release")/kernel/drivers/$module.ko"
done
echo "FloppyKernel 5.10 + KernelSU Next v3.5.0 build complete"

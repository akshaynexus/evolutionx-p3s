#!/usr/bin/env bash
# Use the existing Android tree as a read-only seed for a native 5.10 build.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
repo="$(cd "$here/../.." && pwd -P)"
android="$(realpath -e "${EVO_ROOT:-$HOME/builds/evox-cnb}")"
kernel="$(realpath -e "${FLOPPY_SRC:-$repo/out/floppy-510/kernel}")"
work="$(realpath -e "${FLOPPY_OUT:-$repo/out/floppy-510}")"
variant="${1:?Expected p3s or p3sks}"
primary="$(realpath -e "$android/out")"
case "$variant" in
    p3s) model=SM-G998B; seed="$primary" ;;
    p3sks) model=SM-G998N; seed="$(realpath -e "${P3SKS_OUT:-$HOME/evox-out-p3sks}")" ;;
    *) echo "Expected p3s or p3sks" >&2; exit 2 ;;
esac
source "$repo/scripts/ak-progress.sh"
evox_ak_build "Evolution X · $model · experimental/floppy-5.10" bash "$here/rom.sh" "$variant"
case "$primary/" in "$android/"*) echo "Expected out/ to point outside the source checkout" >&2; exit 2;; esac
grep -Fxq "PREVIOUS_BUILD_CONFIG := lineage_$variant-userdebug" "$seed/target/product/p3s/previous_build_config.mk"
test -s "$kernel/arch/arm64/configs/vendor/p3s.config"
test -s "$work/build/modules.load.recovery"
ccache="$(command -v ccache)"
state="$work/$variant"
mkdir -p "$state"/{home,src,src-work,out,out-work,tmp}
exec 7>"$state/.lock"
flock -n 7 || { echo "The experimental output is busy" >&2; exit 1; }
exec 6<"$work/kernel.lock"
flock -ns 6 || { echo "Kernel preflight is running" >&2; exit 1; }
exec 8<"$seed/.lock"
flock -n 8 || { echo "The release seed is busy" >&2; exit 1; }
if [[ -e "$seed/.siso_lock" ]]; then
    exec 9<"$seed/.siso_lock"
    flock -ns 9 || { echo "The release seed is busy" >&2; exit 1; }
fi

# Fail fast if the real 5.10 release and embedded config cannot satisfy the
# selected Android vendor and framework matrices. The OTA build checks again.
reference="$seed/target/product/p3s"
"$seed/host/linux-x86/bin/checkvintf" --check-compat \
    --kernel "$work/build/release.txt:$work/build/embedded.config" \
    --dirmap "/system:$reference/system" --dirmap "/vendor:$reference/vendor" \
    --dirmap "/product:$reference/product" --dirmap "/system_ext:$reference/system_ext" \
    --dirmap "/odm:$reference/odm" \
    --dirmap "/apex:$reference/obj/PACKAGING/check_vintf_all_intermediates/apex" \
    --property ro.product.first_api_level=30

# Stage the device and Android header changes privately. Even a rejected
# patch or a failed multilib check cannot edit the release source tree.
stage="$(mktemp -d "$state/inputs.XXXXXX")"
inputs=(device/samsung/p3s/BoardConfig.mk device/samsung/universal2100-common/BoardConfigCommon.mk
        device/samsung/universal2100-common/init/ueventd.exynos2100.rc vendor/lineage/tools/clean_headers.sh)
(cd "$android" && cp --parents "${inputs[@]}" "$stage")
(cd "$stage" && export GIT_CEILING_DIRECTORIES="$state" && git apply --check "$here/device.patch" && git apply "$here/device.patch")
bash "$here/headers.sh" "$android" "$stage" "$work/build/obj"
# The bootstrap rule uses env -i. Pass GC limits to soong_build itself,
# not just the wrapper. This read-only replacement exists only in bwrap.
soong=build/soong/ui/build/soong.go
grep -Fq 'invocationEnv := make(map[string]string)' "$android/$soong"
sed '/invocationEnv := make(map\[string\]string)/a\
	invocationEnv["GOMEMLIMIT"] = "20GiB"\
	invocationEnv["GOGC"] = "35"' "$android/$soong" >"$stage/soong.go"
grep -Fq 'invocationEnv["GOMEMLIMIT"]' "$stage/soong.go"
# Keep input mtimes stable across retries. A new timestamp on a makefile
# alone can trigger a lengthy graph rebuild on an unchanged tree.
for path in soong.go "${inputs[@]}"; do
    if cmp -s "$stage/$path" "$state/inputs/$path"; then
        touch -r "$state/inputs/$path" "$stage/$path"
    fi
done
ln -sfnT "${stage##*/}" "$state/inputs"
mounts=(--ro-bind "$stage/soong.go" "$android/$soong")
for path in "${inputs[@]}"; do
    mounts+=(--ro-bind "$stage/$path" "$android/$path")
done
for name in modules.load modules.load.recovery; do
    mounts+=(--ro-bind "$work/build/$name" "$android/device/samsung/p3s/$name")
done
# Hide every 5.4 object, module and depmod cache from the private build.
product="$primary/target/product/p3s"
for path in obj/KERNEL_OBJ obj/DTB_OBJ obj/DTBO_OBJ obj/PACKAGING/kernel_modules_intermediates \
            vendor_ramdisk/lib/modules recovery/root/lib/modules vendor_dlkm/lib/modules; do
    mkdir -p "$state/clean/$path"
    mounts+=(--bind "$state/clean/$path" "$product/$path")
done
bwrap --unshare-all --die-with-parent --clearenv \
    --setenv HOME "$HOME" --setenv PATH /usr/bin:/bin --setenv USER "$(id -un)" \
    --setenv EVO_ROOT "$android" --setenv EVO_VARIANT "$variant" --setenv JOBS "${JOBS:-10}" \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --ro-bind /etc /etc --dev /dev --proc /proc --ro-bind /sys/devices/system/cpu /sys/devices/system/cpu \
    --bind "$state/tmp" /tmp --bind "$state/home" "$HOME" --ro-bind "$ccache" "$HOME/.local/bin/ccache" \
    --overlay-src "$android" --overlay "$state/src" "$state/src-work" "$android" \
    --overlay-src "$seed" --overlay "$state/out" "$state/out-work" "$primary" \
    --ro-bind "$kernel" "$android/kernel/samsung/universal2100" "${mounts[@]}" \
    --ro-bind "$here" /experiment --chdir "$android" -- /bin/bash /experiment/android.sh

ota="$state/out/target/product/p3s/lineage_${variant}-ota.zip"
test -s "$ota"
python3 -B "$here/verify.py" "$ota" "$variant" "$state/clean/obj/KERNEL_OBJ" \
    "$seed/host/linux-x86/bin" "$android" "$work/build" --export "$state/artifacts"

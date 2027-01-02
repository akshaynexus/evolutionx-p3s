#!/usr/bin/env bash
# Inside the private Android mount namespace. No credentials or network.
set -eo pipefail
cd "$EVO_ROOT"
[[ -f /experiment/android.sh && "$(stat -f -c %T out/)" == overlayfs ]] || {
    echo "Run this script through the private ROM builder" >&2
    exit 2
}
# OverlayFS cannot rename a directory inherited from the lower layer.
# Hide the seed's empty metrics directory before Soong rotates it.
if [[ -d out/soong/metrics_aggregation ]]; then
    rmdir --ignore-fail-on-non-empty out/soong/metrics_aggregation
fi
bash /experiment/module-dirs.sh
export OUT_DIR=out LC_ALL=C SOONG_INCREMENTAL_ANALYSIS=false
export GOMEMLIMIT=17GiB GOGC=35 GOMAXPROCS="$JOBS"
export USE_CCACHE=1 CCACHE_EXEC="$HOME/.local/bin/ccache" CCACHE_DIR="$HOME/ccache"
export PATH="$HOME/.local/bin:$PATH"
shim=prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/sysroot/usr/lib/libcrypt.so.1
if [[ -e "$shim" ]]; then
    mkdir -p "$HOME/.local/lib/evox-libcrypt1"
    cp -Lf "$shim" "$HOME/.local/lib/evox-libcrypt1/libcrypt.so.1"
    export LD_LIBRARY_PATH="$HOME/.local/lib/evox-libcrypt1" ALLOW_NINJA_ENV=true
fi
"$CCACHE_EXEC" -M 25G >/dev/null
source build/envsetup.sh
lunch "lineage_${EVO_VARIANT}-cp2a-userdebug"
m -j"$JOBS" otapackage bootimage vendorbootimage dtboimage recoveryimage vbmetaimage
echo "Experimental Android package build complete"

#!/usr/bin/env bash
#
# Evolution X Android 17 (cnb or cnb-q2) build helper for Samsung Galaxy S21 Ultra Exynos (p3s).
#
# Auto-tunes for both high-RAM cloud build VMs (e.g. GCP 64-96 vCPU / 256+ GiB RAM)
# and 30-32 GiB laptops (with an isolated 95%-RAM-capped systemd user scope).
#
# Usage:
#   ./scripts/build.sh              -> lunch the selected userdebug target && m evolution
#   ./scripts/build.sh all          -> evolution + recoveryimage + boot/vendor_boot/dtbo/vbmeta
#   ./scripts/build.sh recovery     -> recoveryimage
#   ./scripts/build.sh boot         -> bootimage vendorbootimage dtboimage
#   ./scripts/build.sh target-files  -> unsigned target-files for private-key signing
#   ./scripts/build.sh env          -> interactive shell with lunch configured
#
set -euo pipefail

MEM_GB="$(awk '/MemTotal:/ {printf "%d", $2/1024/1024}' /proc/meminfo)"

# On <=48 GiB hosts, isolate the build in its own systemd user scope capped at
# 95% of physical RAM so heavy Soong/linker spikes cannot OOM-kill the desktop
# or parent agent scope. Skip on large cloud build servers (>=64 GiB RAM).
if [ "$MEM_GB" -lt 64 ] && [ -z "${EVOX_IN_MEM_SCOPE:-}" ] && [ "${EVOX_DISABLE_MEM_SCOPE:-0}" != "1" ] && command -v systemd-run >/dev/null 2>&1; then
  MEM_TOTAL_MB="$(awk '/MemTotal:/ {printf "%d", $2/1024}' /proc/meminfo)"
  MEM_MAX_MB="${MEM_MAX_MB:-$(( MEM_TOTAL_MB * 95 / 100 ))}"
  MEM_HIGH_MB="${MEM_HIGH_MB:-$(( MEM_TOTAL_MB * 85 / 100 ))}"
  if systemd-run --user --scope \
      -p "MemoryHigh=${MEM_HIGH_MB}M" \
      -p "MemoryMax=${MEM_MAX_MB}M" \
      -- true >/dev/null 2>&1; then
    exec systemd-run --user --scope \
      --unit="evox-p3s-build-$$" \
      -p "MemoryHigh=${MEM_HIGH_MB}M" \
      -p "MemoryMax=${MEM_MAX_MB}M" \
      -- env EVOX_IN_MEM_SCOPE=1 "$0" "$@"
  fi
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/branch-config.sh"
if [[ ${1:-} != env ]]; then
  source "$SCRIPT_DIR/ak-progress.sh"
  evox_ak_build "Evolution X · $MODEL · $EVO_BRANCH" bash "$SCRIPT_DIR/build.sh" "$@"
fi
if [[ $EVO_VARIANT == p3sks && ! -s "$EVO_ROOT/vendor/samsung/p3sks/variant.mk" ]]; then
  echo "Prepare SM-G998N firmware with EVO_VARIANT=p3sks scripts/fetch-and-extract-blobs.sh first." >&2
  exit 1
fi

TOTAL_CPUS="$(nproc --all)"
JOBS="${JOBS:-$TOTAL_CPUS}"

# Scale Go Soong GC and ccache for host RAM.
# Note: Do NOT export a global _JAVA_OPTIONS=-Xmx... because the JVM reads it
# after Soong's per-tool -Xmx flags (e.g. R8's -Xmx4096M), causing parallel JVMs
# to balloon past host RAM into swap.
if [ "$MEM_GB" -ge 128 ]; then
  CCACHE_SIZE="${CCACHE_SIZE:-100G}"
  # On >=128 GiB cloud VMs, prefer uncompressed /dev/shm/ccache if /dev/shm has >=64 GiB free.
  SHM_AVAIL_GB="$(df -BG /dev/shm 2>/dev/null | awk 'NR==2 {gsub("G","",$4); print $4}' || echo 0)"
  if [ -z "${CCACHE_DIR:-}" ] && [ "${SHM_AVAIL_GB:-0}" -ge 64 ]; then
    CCACHE_DIR="$CCACHE_RAM"
    CCACHE_COMPRESS="${CCACHE_COMPRESS:-0}"
  else
    CCACHE_DIR="${CCACHE_DIR:-$CCACHE_DISK}"
    CCACHE_COMPRESS="${CCACHE_COMPRESS:-1}"
  fi
elif [ "$MEM_GB" -ge 60 ]; then
  CCACHE_DIR="${CCACHE_DIR:-$CCACHE_DISK}"
  CCACHE_SIZE="${CCACHE_SIZE:-100G}"
  # Skip double-compression if CCACHE_DIR is on a Btrfs filesystem with compression.
  if [ -z "${CCACHE_COMPRESS:-}" ]; then
    if findmnt -n -o FSTYPE,OPTIONS -T "$(dirname "$CCACHE_DIR")" 2>/dev/null | grep -q 'btrfs.*compress='; then
      CCACHE_COMPRESS="0"
    else
      CCACHE_COMPRESS="1"
    fi
  fi
else
  CCACHE_DIR="${CCACHE_DIR:-$CCACHE_DISK}"
  CCACHE_SIZE="${CCACHE_SIZE:-50G}"
  CCACHE_COMPRESS="${CCACHE_COMPRESS:-1}"
  export GOGC="${GOGC:-25}"
  export GOMEMLIMIT="${GOMEMLIMIT:-22GiB}"
  export SOONG_INCREMENTAL_ANALYSIS="${SOONG_INCREMENTAL_ANALYSIS:-false}"
fi

# Locate ccache (system PATH or Linuxbrew).
if [ -z "${CCACHE_EXEC:-}" ]; then
  if command -v ccache >/dev/null 2>&1; then
    CCACHE_EXEC="$(command -v ccache)"
  elif [ -x /home/linuxbrew/.linuxbrew/bin/ccache ]; then
    CCACHE_EXEC="/home/linuxbrew/.linuxbrew/bin/ccache"
  else
    echo "ERROR: ccache not found in PATH or /home/linuxbrew/.linuxbrew/bin/ccache" >&2
    exit 1
  fi
fi

mkdir -p "$CCACHE_DIR" "$CCACHE_DISK" "$ARTIFACTS_DIR"
export USE_CCACHE=1
export CCACHE_EXEC
export CCACHE_DIR
if [ "${CCACHE_COMPRESS:-1}" = "0" ] || [ "${CCACHE_COMPRESS:-1}" = "false" ]; then
  unset CCACHE_COMPRESS
  export CCACHE_NOCOMPRESS=true
else
  unset CCACHE_NOCOMPRESS
  export CCACHE_COMPRESS=true
fi
export LC_ALL=C
if [ -n "${JAVA_XMX:-}" ]; then
  export _JAVA_OPTIONS="${_JAVA_OPTIONS:--Xmx${JAVA_XMX}}"
fi
export PATH="/home/linuxbrew/.linuxbrew/bin:$HOME/.local/bin:$PATH"

# LineageOS's prebuilt perl (used during kernel build) links against libcrypt.so.1.
# Modern rolling distros (Arch/CachyOS/Fedora) ship libcrypt.so.2 unless libxcrypt-compat
# is installed. Fall back automatically to the single libcrypt.so.1 from AOSP's host sysroot.
if ! ldconfig -p 2>/dev/null | awk '/libcrypt\.so\.1/ {found=1} END {exit !found}'; then
  LIBCRYPT_SRC="$EVO_ROOT/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/sysroot/usr/lib/libcrypt.so.1"
  if [ -e "$LIBCRYPT_SRC" ]; then
    LIBCRYPT_SHIM_DIR="$HOME/.local/lib/evox-libcrypt1"
    mkdir -p "$LIBCRYPT_SHIM_DIR"
    cp -Lf "$LIBCRYPT_SRC" "$LIBCRYPT_SHIM_DIR/libcrypt.so.1"
    export LD_LIBRARY_PATH="$LIBCRYPT_SHIM_DIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export ALLOW_NINJA_ENV=true
  fi
fi

"$CCACHE_EXEC" -M "$CCACHE_SIZE" >/dev/null

# If using RAM ccache, seed from disk cache on start and flush back on exit.
if [ "$CCACHE_DIR" = "$CCACHE_RAM" ] && [ -d "$CCACHE_DISK" ]; then
  if [ -z "$(ls -A "$CCACHE_DIR" 2>/dev/null)" ] && [ -n "$(ls -A "$CCACHE_DISK" 2>/dev/null)" ]; then
    rsync -a "$CCACHE_DISK/" "$CCACHE_DIR/" || true
  fi
  trap 'rsync -a "$CCACHE_DIR/" "$CCACHE_DISK/" || true' EXIT
fi

cd "$EVO_ROOT"
LOGFILE="$EVO_ROOT/livelog$VARIANT_SUFFIX"
exec > >(tee -a "$LOGFILE") 2>&1

echo "=== Evolution X p3s build ($(date -Iseconds)) ==="
echo "EVO_BRANCH=$EVO_BRANCH  EVO_ROOT=$EVO_ROOT"
echo "LUNCH_TARGET=$LUNCH_TARGET  JOBS=$JOBS  MEM_GB=${MEM_GB}G  JAVA_XMX=${JAVA_XMX:-soong-default}"
echo "CCACHE_DIR=$CCACHE_DIR ($CCACHE_SIZE, compress=${CCACHE_COMPRESS:-false})  SCOPE=${EVOX_IN_MEM_SCOPE:-0}"

# shellcheck disable=SC1091
set +u
source build/envsetup.sh
lunch "$LUNCH_TARGET"
set -u

M_ARGS=()
if [ -n "${WITH_DEXPREOPT:-}" ]; then
  M_ARGS+=("WITH_DEXPREOPT=${WITH_DEXPREOPT}")
fi

# Kbuild runs setlocalversion for the kernel, DTB, DTBO and modules. Resolve
# the Git suffix once as the checkout owner, before Ninja enters its sandbox.
# The subshell keeps this cleanup separate from the RAM ccache EXIT trap.
build_p3s_images() (
  local kernel="$PWD/kernel/samsung/universal2100"
  local cache="$kernel/.scmversion" work="$kernel/.evox-scm" lock
  if [[ ${EVOX_CACHE_KERNEL_VERSION:-1} == 1 && -e "$kernel/.git" &&
        -f "$kernel/scripts/setlocalversion" && -w "$kernel" &&
        -z ${BRANCH:-} && -z ${KMI_GENERATION:-} ]] && command -v flock >/dev/null; then
    exec {lock}<"$kernel"
    flock -n "$lock" || { echo "Another build is using $kernel" >&2; exit 1; }

    cleanup_kernel_version() {
      # Only remove our own hard link, including after a killed prior build.
      if [[ ! -L "$cache" && "$cache" -ef "$work/.scmversion" ]]; then
        unlink "$cache"
      fi
      if [[ -f "$work/.scmversion" ]]; then unlink "$work/.scmversion"; fi
      rmdir "$work"
    }

    if [[ -d "$work" && ! -L "$work" && ! -L "$cache" &&
          ! -L "$work/.scmversion" && "$cache" -ef "$work/.scmversion" ]]; then
      cleanup_kernel_version
    fi
    if [[ ! -e "$cache" && ! -L "$cache" && ! -e "$work" ]] && mkdir "$work"; then
      trap cleanup_kernel_version EXIT
      (cd "$work" && sh "$kernel/scripts/setlocalversion" --save-scmversion "$kernel")
      ln -T "$work/.scmversion" "$cache"
      echo "Kernel SCM suffix for this build: $(cat "$cache")"
    fi
  fi
  m -j"$JOBS" "${M_ARGS[@]}" "$@"
)

case "${1:-evolution}" in
  env)
    exec bash
    ;;
  boot)
    build_p3s_images bootimage vendorbootimage dtboimage
    ;;
  recovery)
    build_p3s_images recoveryimage
    ;;
  all)
    build_p3s_images evolution recoveryimage bootimage vendorbootimage dtboimage vbmetaimage
    ;;
  evolution)
    build_p3s_images evolution
    ;;
  target-files)
    # Unsigned package input for tools/signing/keys.py.
    build_p3s_images target-files-package otatools
    ;;
  *)
    m -j"$JOBS" "${M_ARGS[@]}" "$@"
    ;;
esac

# Replace the unofficial placeholder URL from createjson.py for the stable ROM.
# This only stages metadata locally. Publishing is a separate release step.
if [[ $EVO_BRANCH == cnb && ${1:-evolution} =~ ^(all|evolution)$ ]]; then
  if [[ -f "$OUT_PROD/p3s.json" ]]; then
    "$SCRIPT_DIR/ota.py" "$OUT_PROD" --output "$OUT_PROD/p3s.json"
  fi
fi

echo "=== ccache summary ==="
"$CCACHE_EXEC" -s | head -n 15
echo "=== Evolution X build complete ==="

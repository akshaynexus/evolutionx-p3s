#!/usr/bin/env bash
#
# End-to-end automated Evolution X Android 17 (cnb or cnb-q2) build pipeline for SM-G998B (p3s).
# Designed for high-CPU GCP Spot VMs (e.g. c3-standard-88 / n2-standard-64) or local builds.
#
# Pipeline:
#   1. Sync Evolution X + pinned Exynos 2100 / p3s roomservice.xml
#   2. Apply forward-ported Android 17 + Evolution X patches & extra files
#   3. Fetch stock G998BXXSJHZC2 firmware via Samsung FUS & extract p3s vendor blobs
#   4. Build: lunch the selected p3s target && m evolution recoveryimage bootimage vendorbootimage dtboimage vbmetaimage
#   5. Verify VINTF (COMPATIBLE), unzip -t, copy final artifacts & generate SHA-256 sums + pinned manifest
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/branch-config.sh"
export EVO_BRANCH EVO_ROOT FW_DIR ARTIFACTS_DIR CCACHE_DISK
export PATH="$HOME/.local/bin:$PATH"

mkdir -p "$EVO_ROOT" "$FW_DIR" "$ARTIFACTS_DIR" "$CCACHE_DISK"

echo "============================================================"
echo " Evolution X 17 ($EVO_BRANCH) Full Build Pipeline for Galaxy S21 Ultra (p3s)"
echo " EVO_ROOT      : $EVO_ROOT"
echo " FW_DIR        : $FW_DIR"
echo " ARTIFACTS_DIR : $ARTIFACTS_DIR"
echo " CPUs / RAM    : $(nproc --all) threads / $(awk '/MemTotal:/ {printf "%d GiB", $2/1024/1024}' /proc/meminfo)"
echo "============================================================"

echo ">>> [1/5] Syncing Evolution X $EVO_BRANCH + $ROOMSERVICE"
# On GCP (high bandwidth to android.googlesource.com), NET_JOBS=8 is fast and safe; override via NET_JOBS=...
NET_JOBS="${NET_JOBS:-8}" "$SCRIPT_DIR/sync.sh"

echo ">>> [2/5] Applying patches for $EVO_BRANCH"
"$SCRIPT_DIR/apply-patches.sh"

if [[ $EVO_VARIANT == p3sks ]]; then
  "$SCRIPT_DIR/fetch-and-extract-blobs.sh"
elif [ -f "$EVO_ROOT/vendor/samsung/p3s/p3s-vendor.mk" ]; then
  echo ">>> [3/5] Skipping blob extraction (vendor/samsung/p3s already synced from EvolutionXS21UE/vendor_samsung_p3s)"
else
  echo ">>> [3/5] Fetching stock G998BXXSJHZC2 firmware & extracting p3s blobs"
  "$SCRIPT_DIR/fetch-and-extract-blobs.sh"
fi

echo ">>> [4/5] Building Evolution X ROM + recovery + boot/vendor_boot/dtbo/vbmeta"
"$SCRIPT_DIR/build.sh" all

echo ">>> [5/5] Collecting & verifying build artifacts"
EXTRA_FILES=()
if [[ $EVO_BRANCH == cnb ]]; then
  ROM_ZIP="$OUT_PROD/$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["response"][0]["filename"])' "$OUT_PROD/p3s.json")"
  EXTRA_FILES+=("$EVO_VARIANT.json")
  cp -f "$OUT_PROD/p3s.json" "$ARTIFACTS_DIR/$EVO_VARIANT.json"
else
  ROM_ZIP="$(ls -1t "$OUT_PROD"/EvolutionX-*.zip | head -n 1)"
fi

if [ -z "$ROM_ZIP" ] || [ ! -f "$ROM_ZIP" ]; then
  echo "ERROR: EvolutionX-*.zip not found in $OUT_PROD" >&2
  exit 1
fi

echo "Testing archive integrity: $ROM_ZIP"
unzip -t "$ROM_ZIP" >/dev/null

cp -f "$ROM_ZIP" "$ARTIFACTS_DIR/"
for img in recovery.img boot.img vendor_boot.img dtbo.img vbmeta.img; do
  if [ -f "$OUT_PROD/$img" ]; then
    cp -f "$OUT_PROD/$img" "$ARTIFACTS_DIR/"
  fi
done

(cd "$EVO_ROOT" && repo manifest -r -o "$ARTIFACTS_DIR/p3s-evox-build-manifest.xml")

(
  cd "$ARTIFACTS_DIR"
  sha256sum "$(basename "$ROM_ZIP")" recovery.img boot.img vendor_boot.img dtbo.img vbmeta.img "${EXTRA_FILES[@]}" 2>/dev/null \
    > artifacts-SHA256SUMS
)

echo "=== Verification Summary ==="
grep -E 'COMPATIBLE|Package Complete|build completed successfully' "$EVO_ROOT/livelog$VARIANT_SUFFIX" | tail -n 10 || true
echo "=== Final Artifacts in $ARTIFACTS_DIR ==="
ls -lh "$ARTIFACTS_DIR"
cat "$ARTIFACTS_DIR/artifacts-SHA256SUMS"

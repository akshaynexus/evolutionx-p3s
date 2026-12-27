#!/usr/bin/env bash
#
# Extract proprietary SM-G998B (p3s) vendor blobs from a matching stock G998BXXSJHZC2 dump.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/branch-config.sh"
DUMP_DIR="$(realpath -m "${1:-$FW_DIR/dump}")"

if [ ! -d "$DUMP_DIR/vendor" ]; then
  echo "ERROR: Expected stock vendor dump at $DUMP_DIR/vendor" >&2
  echo "Usage: $0 /path/to/p3s-firmware/dump" >&2
  exit 1
fi

if [[ "$EVO_VARIANT" == p3sks ]]; then
  shopt -s nullglob
  ap=("$(realpath -m "$FW_DIR")"/unpacked/AP_G998NKSSCHZA9_*.tar.md5)
  if (( ${#ap[@]} != 1 )); then
    echo "Expected one Korean AP archive in $FW_DIR/unpacked" >&2
    exit 1
  fi
  cd "$EVO_ROOT"
  exec python3 device/samsung/p3s/korea/prepare.py "$DUMP_DIR/vendor" "${ap[0]}"
fi

echo "=== Verifying stock G998BXXSJHZC2 audio & haptic firmware checksums ==="
expected_apvd="c38f37fc1083a475d74a3d034b75e9c9cc5195a0dd2e2935ea8750325316eb1b"
expected_txse4="68e449f625036c9d2ad9fbd45e7bd25c66d603de68811669716e0c02447208f7"
actual_apvd="$(sha256sum "$DUMP_DIR/vendor/firmware/APVD_AUDIO_SLSI.bin" | awk '{print $1}')"
actual_txse4="$(sha256sum "$DUMP_DIR/vendor/firmware/txse4.bin" | awk '{print $1}')"

if [ "$actual_apvd" != "$expected_apvd" ] || [ "$actual_txse4" != "$expected_txse4" ]; then
  echo "ERROR: Stock ABOX firmware SHA-256 mismatch!" >&2
  echo "  APVD_AUDIO_SLSI.bin: got $actual_apvd expected $expected_apvd" >&2
  echo "  txse4.bin:           got $actual_txse4 expected $expected_txse4" >&2
  exit 1
fi

for f in cs40l20.bin cs40l25a.wmfw cs40l25a_exc.bin cs40l25a_f0.bin; do
  if [ ! -f "$DUMP_DIR/vendor/firmware/$f" ]; then
    echo "ERROR: Missing stock haptic firmware $DUMP_DIR/vendor/firmware/$f" >&2
    exit 1
  fi
done

echo "Stock firmware checksums verified."
echo "=== Running device/samsung/p3s/extract-files.py --only-target ==="
cd "$EVO_ROOT/device/samsung/p3s"
./extract-files.py --only-target "$DUMP_DIR"

echo "=== Verifying extracted vendor/samsung/p3s ==="
for f in APVD_AUDIO_SLSI.bin txse4.bin cs40l20.bin cs40l25a.wmfw cs40l25a_exc.bin cs40l25a_f0.bin; do
  cmp -s "$DUMP_DIR/vendor/firmware/$f" "$EVO_ROOT/vendor/samsung/p3s/proprietary/vendor/firmware/$f"
  echo "  Verified exact copy: vendor/firmware/$f"
done
echo "Done."

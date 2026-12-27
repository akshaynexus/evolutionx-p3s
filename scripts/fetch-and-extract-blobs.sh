#!/usr/bin/env bash
#
# Download variant-specific stock firmware from Samsung FUS,
# unpack vendor.img (via lpunpack or LineageOS extract-utils lp.py), dump
# /vendor with debugfs, verify firmware SHA-256 hashes, and extract p3s blobs.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/branch-config.sh"

if [[ "$EVO_VARIANT" == p3sks ]]; then
  if [[ ! -f "$EVO_ROOT/device/samsung/p3s/korea/prepare.py" ]]; then
    echo "Sync the cnb device tree with the p3sks product before downloading firmware." >&2
    exit 1
  fi
  REGION=KOO
  VERSION=G998NKSSCHZA9/G998NOKRCHZA9/G998NKOSCHZA5/G998NKSSCHZA9
  if [[ -s "$EVO_ROOT/vendor/samsung/p3sks/variant.mk" &&
        -s "$EVO_ROOT/vendor/samsung/p3sks/dtbo.img" &&
        -s "$EVO_ROOT/vendor/samsung/p3sks/releasetools.py" ]]; then
    echo "Using previously staged SM-G998N firmware"
    exit 0
  fi
else
  REGION="${FUS_REGION:-DBT}"
  VERSION="${FUS_VERSION:-G998BXXSJHZC2/G998BOXMJHZC2/G998BXXSJHZA6/G998BXXSJHZC2}"
fi
FW_DIR="$(realpath -m "$FW_DIR")"

mkdir -p "$FW_DIR/unpacked" "$FW_DIR/parts" "$FW_DIR/dump/vendor" "$FW_DIR/dump/odm"

if [ ! -f "$FW_DIR/dump/vendor/firmware/APVD_AUDIO_SLSI.bin" ]; then
  if ! ls "$FW_DIR"/"${MODEL}"_*.zip >/dev/null 2>&1; then
    echo "=== Downloading official $MODEL firmware ($VERSION) from Samsung FUS ==="
    python3 "$SCRIPT_DIR/samfirm.py" dl -m "$MODEL" -r "$REGION" -v "$VERSION" -o "$FW_DIR"
  else
    echo "=== Using already-downloaded $MODEL firmware zip in $FW_DIR ==="
  fi

  cd "$FW_DIR"

  for ZIP_FILE in "${MODEL}"_*.zip; do
    AP_FILE="$(unzip -Z1 "$ZIP_FILE" | grep "^AP_${VERSION%%/*}_" || true)"
    if [[ -n $AP_FILE ]]; then break; fi
  done
  [[ $AP_FILE == AP_* && $AP_FILE != */* && $AP_FILE != *$'\n'* ]] ||
    { echo "Missing or ambiguous AP for $MODEL $VERSION" >&2; exit 1; }
  echo "=== Extracting $AP_FILE -> super.img.lz4 ==="
  unzip -o "$ZIP_FILE" "$AP_FILE" -d unpacked
  tar -xf "unpacked/$AP_FILE" -C unpacked super.img.lz4
  if [[ "$EVO_VARIANT" == p3s ]]; then
    rm -f "unpacked/$AP_FILE"
  fi

  echo "=== Decompressing super.img.lz4 ==="
  lz4 -d -f unpacked/super.img.lz4 unpacked/super.img.sparse
  rm -f unpacked/super.img.lz4

  echo "=== Unsparsing super.img ==="
  if command -v simg2img >/dev/null 2>&1; then
    simg2img unpacked/super.img.sparse unpacked/super.img
  else
    PYTHONPATH="$EVO_ROOT/tools/extract-utils" python3 -c \
      "from extract_utils.sparse_img import unsparse_images; unsparse_images(['unpacked/super.img.sparse'], 'unpacked/super.img')"
  fi
  rm -f unpacked/super.img.sparse

  echo "=== Extracting vendor.img from super.img ==="
  if command -v lpunpack >/dev/null 2>&1; then
    lpunpack -p vendor unpacked/super.img parts/
  else
    PYTHONPATH="$EVO_ROOT/tools/extract-utils" python3 -c \
      "from extract_utils.lp import LpImage; LpImage(open('unpacked/super.img', 'rb')).extract_partition('vendor', 'parts/vendor.img')"
  fi
  rm -f unpacked/super.img

  echo "=== Dumping vendor.img via debugfs ==="
  debugfs -R "rdump / $FW_DIR/dump/vendor" "$FW_DIR/parts/vendor.img" >/dev/null 2>&1
  rm -f "$FW_DIR/parts/vendor.img"
else
  echo "Stock vendor dump already present at $FW_DIR/dump/vendor; skipping FUS download."
fi

EVO_ROOT="$EVO_ROOT" FW_DIR="$FW_DIR" "$SCRIPT_DIR/extract-blobs.sh" "$FW_DIR/dump"

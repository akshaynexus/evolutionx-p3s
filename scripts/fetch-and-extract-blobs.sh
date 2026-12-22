#!/usr/bin/env bash
#
# Download official SM-G998B (G998BXXSJHZC2) stock firmware from Samsung FUS,
# unpack vendor.img (via lpunpack or LineageOS extract-utils lp.py), dump
# /vendor with debugfs, verify firmware SHA-256 hashes, and extract p3s blobs.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -z "${EVO_ROOT:-}" ]; then
  if [ -d /mnt/disks/build/evox-cnb ]; then
    EVO_ROOT="/mnt/disks/build/evox-cnb"
  else
    EVO_ROOT="${HOME}/builds/evox-cnb"
  fi
fi

if [ -z "${FW_DIR:-}" ]; then
  if [ -d /mnt/disks/build ]; then
    FW_DIR="/mnt/disks/build/p3s-firmware"
  else
    FW_DIR="${HOME}/builds/p3s-firmware"
  fi
fi

MODEL="${FUS_MODEL:-SM-G998B}"
REGION="${FUS_REGION:-DBT}"
VERSION="${FUS_VERSION:-G998BXXSJHZC2/G998BOXMJHZC2/G998BXXSJHZA6/G998BXXSJHZC2}"

mkdir -p "$FW_DIR/unpacked" "$FW_DIR/parts" "$FW_DIR/dump/vendor" "$FW_DIR/dump/odm"

if [ ! -f "$FW_DIR/dump/vendor/firmware/APVD_AUDIO_SLSI.bin" ]; then
  if ! ls "$FW_DIR"/SM-G998B_*.zip* >/dev/null 2>&1; then
    echo "=== Downloading official SM-G998B firmware ($VERSION) from Samsung FUS ==="
    python3 "$SCRIPT_DIR/samfirm.py" dl -m "$MODEL" -r "$REGION" -v "$VERSION" -o "$FW_DIR"
  else
    echo "=== Using already-downloaded SM-G998B firmware zip in $FW_DIR ==="
  fi

  cd "$FW_DIR"
  rm -f SM-G998B_*.enc4 SM-G998B_*.enc2

  ZIP_FILE="$(ls -1 SM-G998B_*.zip* | head -n 1)"
  AP_FILE="$(unzip -Z1 "$ZIP_FILE" | grep '^AP_' | head -n 1)"
  echo "=== Extracting $AP_FILE -> super.img.lz4 ==="
  unzip -o "$ZIP_FILE" "$AP_FILE" -d unpacked
  tar -xf "unpacked/$AP_FILE" -C unpacked super.img.lz4
  rm -f "unpacked/$AP_FILE" "$ZIP_FILE"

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

EVO_ROOT="$EVO_ROOT" "$SCRIPT_DIR/extract-blobs.sh" "$FW_DIR/dump"

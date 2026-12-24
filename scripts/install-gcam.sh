#!/usr/bin/env bash
#
# Optional GCam (BigKaka AGC) installer for Samsung Galaxy S21 Ultra Exynos (p3s / SM-G998B).
#
# Installs GCam as a normal user app over ADB (never bundled in the ROM or device tree,
# keeping full Evolution X Code of Conduct compliance).
#
# Usage:
#   ./scripts/install-gcam.sh [-s SERIAL] [--variant agc96|agc84] [--apk FILE] [--config FILE]
#
# Examples:
#   ./scripts/install-gcam.sh -s R5CR11J9LZJ                  # BigKaka AGC 9.6 (_scan3d) for Android 17
#   ./scripts/install-gcam.sh -s R5CR11J9LZJ --variant agc84  # BigKaka AGC 8.4 (_scan3d) + S21U Exynos config
#   ./scripts/install-gcam.sh -s R5CR11J9LZJ --apk ~/my.apk --config ~/s21u.agc
#
set -euo pipefail

VARIANT="agc96"
SERIAL=""
LOCAL_APK=""
LOCAL_CONFIG=""
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/evox-p3s-gcam"

AGC96_PAGE="https://www.celsoazevedo.com/files/android/google-camera/dev-BigKaka/f/dl98/"
AGC84_PAGE="https://www.celsoazevedo.com/files/android/google-camera/dev-BigKaka/f/dl40/"
AGC84_CONFIG_PAGE="https://www.celsoazevedo.com/files/android/google-camera/configs/c/bigkaka-8-4/"
AGC84_CONFIG_URL="https://www.celsoazevedo.com/files/android/google-camera/configs/f/bigkaka-8-4/202511/S21U-Exynos-Coffee-Conf-V2.agc"

usage() {
  sed -n '3,16p' "$0" | sed 's/^# \{0,1\}//'
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s|--serial) SERIAL="$2"; shift 2 ;;
    --variant)   VARIANT="$2"; shift 2 ;;
    --apk)       LOCAL_APK="$2"; shift 2 ;;
    --config)    LOCAL_CONFIG="$2"; shift 2 ;;
    -h|--help)   usage ;;
    *)           echo "Unknown option: $1" >&2; usage ;;
  esac
done

for cmd in adb curl unzip; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "ERROR: '$cmd' is required." >&2; exit 1; }
done

ADB=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB=(adb -s "$SERIAL")
else
  mapfile -t devs < <(adb devices | awk 'NR>1 && $2=="device" {print $1}')
  if [[ ${#devs[@]} -eq 0 ]]; then
    echo "ERROR: No ADB device connected." >&2
    exit 1
  elif [[ ${#devs[@]} -gt 1 ]]; then
    echo "ERROR: Multiple ADB devices detected (${devs[*]}). Pass -s <SERIAL>." >&2
    exit 1
  fi
  ADB=(adb -s "${devs[0]}")
fi

MODEL="$("${ADB[@]}" shell getprop ro.product.device 2>/dev/null | tr -d '\r')"
echo "Target device: ${ADB[*]} (device=${MODEL:-unknown})"

mkdir -p "$CACHE_DIR"

fetch_from_celso() {
  local page="$1"
  local pattern="$2"
  local out="$3"
  local url
  url="$(curl -fsSL -A 'Mozilla/5.0' "$page" | grep -oE "$pattern" | head -n 1 || true)"
  if [[ -z "$url" ]]; then
    echo "ERROR: Could not find matching APK link on $page" >&2
    exit 1
  fi
  echo "Downloading: $url"
  curl -fSL -A 'Mozilla/5.0' -e "$page" -o "$out" "$url"
}

APK_PATH="$LOCAL_APK"
CONFIG_PATH="$LOCAL_CONFIG"
CONFIG_DEST="/sdcard/Download/AGC.9.6/configs"

if [[ -z "$APK_PATH" ]]; then
  case "$VARIANT" in
    agc96)
      APK_PATH="$CACHE_DIR/AGC9.6_scan3d.apk"
      CONFIG_DEST="/sdcard/Download/AGC.9.6/configs"
      if [[ ! -s "$APK_PATH" ]]; then
        fetch_from_celso "$AGC96_PAGE" 'https://[^"]*AGC9\.6[^"]*_scan3d\.apk' "$APK_PATH"
      fi
      ;;
    agc84)
      APK_PATH="$CACHE_DIR/AGC8.4_scan3d.apk"
      CONFIG_DEST="/sdcard/Download/AGC.8.4/configs"
      if [[ ! -s "$APK_PATH" ]]; then
        fetch_from_celso "$AGC84_PAGE" 'https://[^"]*AGC8\.4[^"]*_scan3d\.apk' "$APK_PATH"
      fi
      if [[ -z "$CONFIG_PATH" ]]; then
        CONFIG_PATH="$CACHE_DIR/S21U-Exynos-Coffee-Conf-V2.agc"
        if [[ ! -s "$CONFIG_PATH" ]]; then
          echo "Downloading S21 Ultra Exynos config: $AGC84_CONFIG_URL"
          curl -fSL -A 'Mozilla/5.0' -e "$AGC84_CONFIG_PAGE" -o "$CONFIG_PATH" "$AGC84_CONFIG_URL"
        fi
      fi
      ;;
    *)
      echo "ERROR: Unsupported --variant '$VARIANT' (use 'agc96' or 'agc84')." >&2
      exit 1
      ;;
  esac
fi

echo "Verifying APK archive integrity..."
unzip -tq "$APK_PATH" >/dev/null

echo "Installing $(basename "$APK_PATH") via ADB..."
"${ADB[@]}" install -r -g "$APK_PATH"

if [[ -n "$CONFIG_PATH" ]]; then
  echo "Pushing config $(basename "$CONFIG_PATH") -> $CONFIG_DEST/"
  "${ADB[@]}" shell "mkdir -p '$CONFIG_DEST'"
  "${ADB[@]}" push "$CONFIG_PATH" "$CONFIG_DEST/$(basename "$CONFIG_PATH")"
fi

cat <<EOF

Done! Quick setup notes for Samsung Galaxy S21 Ultra Exynos (p3s):
  - Exposed HAL camera IDs on this ROM:
      0  = Main 108 MP (12 MP binned, LEVEL_FULL, RAW, OIS, 1080p60)
      1  = Front 40 MP (10 MP binned, 1080p60)
      2  = Ultrawide 12 MP (RAW)
      50 = 10x Periscope Telephoto
      52 = 3x Telephoto
  - If a config was pushed, open AGC -> top-right profile/config icon -> Load Configs
    and select $(basename "${CONFIG_PATH:-your .agc file}") from $CONFIG_DEST/.
EOF

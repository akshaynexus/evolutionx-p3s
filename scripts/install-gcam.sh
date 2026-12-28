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
#   ./scripts/install-gcam.sh                             # BigKaka AGC 9.6 (_scan3d)
#   ./scripts/install-gcam.sh --variant agc84             # BigKaka AGC 8.4 + S21U config
#   ./scripts/install-gcam.sh -s SERIAL --apk ~/my.apk --config ~/s21u.agc
# Requires Android SDK Build Tools (aapt2 or aapt) to check the APK manifest.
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

for cmd in adb unzip; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "ERROR: '$cmd' is required." >&2; exit 1; }
done

find_apk_inspector() {
  local sdk tool
  for tool in aapt2 aapt; do
    if command -v "$tool"; then return 0; fi
  done
  for sdk in "${ANDROID_HOME:-}" "${ANDROID_SDK_ROOT:-}" "$HOME/Android/Sdk"; do
    [[ -n "$sdk" ]] || continue
    tool="$(printf '%s\n' "$sdk"/build-tools/*/aapt2 | sort -V | tail -n 1)"
    if [[ -x "$tool" ]]; then printf '%s\n' "$tool"; return 0; fi
  done
  return 1
}

INSPECTOR="$(find_apk_inspector)" || {
  echo "ERROR: Install Android SDK Build Tools and put aapt2 on PATH or set ANDROID_HOME." >&2
  exit 1
}

check_camera_apk() {
  local badging package version
  badging="$("$INSPECTOR" dump badging "$1")" || {
    echo "ERROR: Unable to inspect the APK manifest." >&2
    return 1
  }
  package="$(sed -n "s/^package: name='\([^']*\)'.*/\1/p" <<< "$badging")"
  version="$(sed -n "s/^package: .*versionName='\([^']*\)'.*/\1/p" <<< "$badging")"
  if [[ -z "$package" || -z "$version" ]]; then
    echo "ERROR: Cannot determine the camera package and version." >&2
    return 1
  fi
  # A port may share the package name. Only the observed pair is known to crash.
  if [[ "$package" == com.google.android.GoogleCamera && "$version" == 11.3.038.1034874806.21 ]]; then
    echo "ERROR: Pixel Camera $version crashes in CameraContentProvider on p3s." >&2
    echo "Use Aperture or a compatible S21 Ultra port. No apps were changed." >&2
    return 1
  fi
}

ADB=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB=(adb -s "$SERIAL")
else
  mapfile -t devs < <(adb devices | awk 'NR>1 && $2=="device" {print $1}')
  if [[ ${#devs[@]} -eq 0 ]]; then
    echo "ERROR: No ADB device connected." >&2
    exit 1
  elif [[ ${#devs[@]} -gt 1 ]]; then
    echo "ERROR: Multiple ADB devices detected. Pass -s <SERIAL>." >&2
    exit 1
  fi
  ADB=(adb -s "${devs[0]}")
fi

MODEL="$("${ADB[@]}" shell getprop ro.product.device 2>/dev/null | tr -d '\r')"
echo "Target device: ${MODEL:-unknown}"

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
check_camera_apk "$APK_PATH"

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
      50 / 52 = Auxiliary telephoto cameras
  - If a config was pushed, open AGC -> top-right profile/config icon -> Load Configs
    and select $(basename "${CONFIG_PATH:-your .agc file}") from $CONFIG_DEST/.
EOF

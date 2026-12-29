#!/usr/bin/env bash
# Build or publish one or both stable variants. Never publish as a side effect of building.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
action="${1:-}"
case "$action" in
  build|verify|cdn|sourceforge|publish) ;;
  *) echo "Usage: $0 {build|verify|cdn|sourceforge|publish} {p3s|p3sks|both}" >&2; exit 1 ;;
esac
case "${2:-}" in
  p3s|p3sks) variants=("$2") ;;
  both) variants=(p3s p3sks) ;;
  *) echo "Choose p3s, p3sks or both" >&2; exit 1 ;;
esac
[[ ${EVO_BRANCH:-cnb} == cnb && $# == 2 ]] || { echo "Expected two arguments and EVO_BRANCH=cnb" >&2; exit 1; }
if [[ ${#variants[@]} == 2 && -n ${OUT_DIR:-}${FW_DIR:-}${ARTIFACTS_DIR:-}${LUNCH_TARGET:-} ]]; then
  echo "For both variants, set BASE_DIR or EVO_ROOT and leave variant-specific paths and lunch targets unset." >&2
  exit 1
fi

run_variant() (
  export EVO_VARIANT="$1"
  source "$SCRIPT_DIR/branch-config.sh"
  export EVO_ROOT FW_DIR ARTIFACTS_DIR
  echo "=== $action $MODEL ($EVO_VARIANT) ==="
  if [[ $action == build ]]; then
    printf 'OUT_DIR=%s\nCCACHE_DISK=%s\n' "$resolved_output" "$(realpath -m -- "$CCACHE_DISK")"
    "$SCRIPT_DIR/apply-patches.sh"
    if [[ $EVO_VARIANT == p3sks ]]; then "$SCRIPT_DIR/fetch-and-extract-blobs.sh"; fi
    if [[ $EVO_VARIANT == p3sks && ( ${EVOX_REUSE_P3S:-0} == 1 || -f "$resolved_output/.evox-variant" ) ]]; then
      bash "$SCRIPT_DIR/build-korean.sh" all
    else
      "$SCRIPT_DIR/build.sh" all
    fi
  fi
  # Android's createjson.py names this file after the shared TARGET_DEVICE.
  file="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["response"][0]["filename"])' "$OUT_PROD/p3s.json")"
  [[ "$file" =~ ^EvolutionX-17\.0-([0-9]{8})-$EVO_VARIANT-12\.5-Unofficial\.zip$ ]] ||
    { echo "Unexpected build filename $file" >&2; exit 1; }
  tag="v12.5-${BASH_REMATCH[1]}-$EVO_VARIANT"
  rom="$OUT_PROD/$file"
  case "$2" in
    check)
      flags=(--verify --check-images)
      if [[ $action == publish || $action == cdn ]]; then flags+=(--preflight); fi
      "$SCRIPT_DIR/ota.py" "$rom" "${flags[@]}"
      ;;
    cdn)
      bash "$SCRIPT_DIR/ak-progress.sh" "Cloudflare R2 · $MODEL · $tag" -- \
        "$SCRIPT_DIR/ota.py" "$rom" --publish-cdn
      ;;
    mirror)
      "$SCRIPT_DIR/upload-sourceforge.sh" "$tag" "$OUT_PROD"
      if [[ $action == publish ]]; then
        bash "$SCRIPT_DIR/ak-progress.sh" "Cloudflare R2 · $MODEL · $tag" -- \
          "$SCRIPT_DIR/ota.py" "$rom" --publish
      fi
      ;;
  esac
)
# Validate all selected releases before making the first one public.
for variant in "${variants[@]}"; do run_variant "$variant" check; done
if [[ $action == cdn || $action == publish ]]; then
  for variant in "${variants[@]}"; do run_variant "$variant" cdn; done
fi
if [[ $action == sourceforge || $action == publish ]]; then
  for variant in "${variants[@]}"; do run_variant "$variant" mirror; done
fi

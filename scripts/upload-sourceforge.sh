#!/usr/bin/env bash
# Upload one complete release under <variant>/<tag>. Pass --stage DIR to
# assemble and inspect the exact upload locally without contacting SourceForge.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TAG="${1:-}"
if [[ ! "$TAG" =~ ^v12\.5-([0-9]{8})-(p3s|p3sks)$ ]]; then
  echo "Usage: $0 v12.5-YYYYMMDD-{p3s|p3sks} [product_dir] [--stage DIR]" >&2
  exit 1
fi
DATE="${BASH_REMATCH[1]}"
EVO_VARIANT="${EVO_VARIANT:-${BASH_REMATCH[2]}}"
[[ "$TAG" == *-"$EVO_VARIANT" ]] || { echo "Tag and variant disagree" >&2; exit 1; }
if [[ -z ${EVO_ROOT:-} && -z ${BASE_DIR:-} && -d /mnt/seagate/builds/evox-cnb ]]; then
  EVO_ROOT=/mnt/seagate/builds/evox-cnb
fi
source "$SCRIPT_DIR/branch-config.sh"
[[ $EVO_BRANCH == cnb ]] || { echo "Stable releases require cnb" >&2; exit 1; }
SF_USER="${SF_USER:-akshaynexus}"
SF_PROJ="${SF_PROJ:-evolutionx-p3s}"
shift
if [[ -n ${1:-} && $1 != --stage ]]; then OUT_PROD="$1"; shift; fi
OUT_PROD="$(realpath "$OUT_PROD")"
ZIP_NAME="EvolutionX-17.0-$DATE-$EVO_VARIANT-12.5-Unofficial.zip"
ROM_ZIP="$OUT_PROD/$ZIP_NAME"
[[ -f $ROM_ZIP ]] || { echo "Missing $ROM_ZIP" >&2; exit 1; }

if [[ $# == 2 && $1 == --stage && -n $2 ]]; then
  STAGE_ROOT="$(realpath -m "$2")"
elif [[ $# == 0 ]]; then
  source "$SCRIPT_DIR/ak-progress.sh"
  evox_ak_build "SourceForge · $MODEL · $TAG" bash "$SCRIPT_DIR/upload-sourceforge.sh" "$TAG" "$OUT_PROD"
  echo "=== Staging SourceForge files ==="
  STAGE_ROOT="$(mktemp -d /tmp/sf-upload-XXXXXX)"
  trap 'rm -rf "$STAGE_ROOT"' EXIT
else
  echo "Unexpected release options" >&2
  exit 1
fi
RELATIVE="$EVO_VARIANT/$TAG"
STAGE="$STAGE_ROOT/$RELATIVE"
checks=(--check-images)
if [[ $# == 0 ]]; then
  export EVO_ROOT
  checks+=(--verify)
fi
echo "Staging $MODEL at $RELATIVE"
unzip -tq "$ROM_ZIP"
"$SCRIPT_DIR/ota.py" "$ROM_ZIP" "${checks[@]}" --stage-files "$STAGE"
cat "$STAGE/SHA256SUMS"
if [[ $# == 2 ]]; then echo "Staged in $STAGE"; exit 0; fi

SF_USER="$SF_USER" SF_PROJ="$SF_PROJ" bash "$SCRIPT_DIR/sf-transfer.sh" "$STAGE_ROOT" "$RELATIVE"

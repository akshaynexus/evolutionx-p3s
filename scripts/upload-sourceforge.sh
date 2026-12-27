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
  STAGE_ROOT="$(mktemp -d /tmp/sf-upload-XXXXXX)"
  trap 'rm -rf "$STAGE_ROOT"' EXIT
else
  echo "Unexpected release options" >&2
  exit 1
fi
RELATIVE="$EVO_VARIANT/$TAG"
# Keep the URL of the already published, byte-pinned international release.
if [[ $TAG == v12.5-20261226-p3s ]]; then RELATIVE="$TAG"; fi
STAGE="$STAGE_ROOT/$RELATIVE"
mkdir -p "$(dirname "$STAGE")"
mkdir "$STAGE"
echo "Staging $MODEL at $RELATIVE"
unzip -tq "$ROM_ZIP"
"$SCRIPT_DIR/ota.py" "$ROM_ZIP" --check-images --output "$STAGE/$EVO_VARIANT.json"
ln -s "$ROM_ZIP" "$STAGE/$ZIP_NAME"
for image in recovery.img vbmeta.img boot.img vendor_boot.img dtbo.img; do
  [[ -s "$OUT_PROD/$image" ]] || { echo "Missing $image" >&2; exit 1; }
  ln -s "$OUT_PROD/$image" "$STAGE/$image"
done
tar -H ustar -C "$OUT_PROD" -cf "$STAGE/recovery-vbmeta-odin.tar" recovery.img vbmeta.img
(
  cd "$STAGE"
  sha256sum "$ZIP_NAME" *.tar *.img "$EVO_VARIANT.json" > SHA256SUMS
  cat SHA256SUMS
)
if [[ $# == 2 ]]; then echo "Staged in $STAGE"; exit 0; fi

# rsync copies the variant directory as well as the tag, creating both on first upload.
rsync -avL --partial-dir=.partial -e "ssh -o BatchMode=yes" \
  "$STAGE_ROOT/" "${SF_USER}@frs.sourceforge.net:/home/frs/project/${SF_PROJ}/"
echo "https://sourceforge.net/projects/${SF_PROJ}/files/$RELATIVE/"

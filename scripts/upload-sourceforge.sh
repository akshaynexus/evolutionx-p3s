#!/usr/bin/env bash
#
# Upload an unsplit Evolution X p3s release bundle (ROM ZIP, Odin recovery+vbmeta
# tar, standalone partition images, p3s.json, and SHA256SUMS) to SourceForge FRS.
#
# Usage:
#   ./scripts/upload-sourceforge.sh <release_tag> [out_dir]
#
# Example:
#   SF_USER=akshaynexus SF_PROJ=evolutionx-p3s \
#     ./scripts/upload-sourceforge.sh v12.5-20261224-p3s
#
set -euo pipefail

TAG="${1:-}"
if [ -z "$TAG" ]; then
  echo "Usage: $0 <release_tag> [out_dir]" >&2
  exit 1
fi

SF_USER="${SF_USER:-akshaynexus}"
SF_PROJ="${SF_PROJ:-evolutionx-p3s}"

if [ -n "${2:-}" ]; then
  OUT_PROD="$2"
elif [ -n "${EVO_ROOT:-}" ]; then
  OUT_PROD="$EVO_ROOT/out/target/product/p3s"
elif [ -d /mnt/seagate/builds/evox-cnb/out/target/product/p3s ]; then
  OUT_PROD="/mnt/seagate/builds/evox-cnb/out/target/product/p3s"
else
  OUT_PROD="${HOME}/builds/evox-cnb/out/target/product/p3s"
fi

ROM_ZIP="$(ls -1t "$OUT_PROD"/EvolutionX-*-p3s-*.zip 2>/dev/null | head -n 1 || true)"
if [ -z "$ROM_ZIP" ] || [ ! -f "$ROM_ZIP" ]; then
  echo "ERROR: No EvolutionX-*-p3s-*.zip found in $OUT_PROD" >&2
  exit 1
fi

STAGE_ROOT="$(mktemp -d /tmp/sf-upload-XXXXXX)"
trap 'rm -rf "$STAGE_ROOT"' EXIT
STAGE="$STAGE_ROOT/$TAG"
mkdir -p "$STAGE"

echo "=== Staging $TAG from $OUT_PROD ==="
ZIP_NAME="$(basename "$ROM_ZIP")"
echo "Verifying ZIP integrity: $ZIP_NAME"
unzip -tq "$ROM_ZIP"

ln -s "$ROM_ZIP" "$STAGE/$ZIP_NAME"
for f in recovery.img vbmeta.img boot.img vendor_boot.img dtbo.img p3s.json; do
  if [ -f "$OUT_PROD/$f" ]; then
    ln -s "$OUT_PROD/$f" "$STAGE/$f"
  fi
done

if [ -f "$OUT_PROD/recovery.img" ] && [ -f "$OUT_PROD/vbmeta.img" ]; then
  echo "Building recovery-vbmeta-odin.tar"
  tar -H ustar -C "$OUT_PROD" -cf "$STAGE/recovery-vbmeta-odin.tar" recovery.img vbmeta.img
fi

(
  cd "$STAGE"
  FILES=("$ZIP_NAME")
  for f in recovery-vbmeta-odin.tar recovery.img vbmeta.img boot.img vendor_boot.img dtbo.img p3s.json; do
    [ -e "$f" ] && FILES+=("$f")
  done
  sha256sum -L "${FILES[@]}" 2>/dev/null || sha256sum "${FILES[@]}"
) > "$STAGE/SHA256SUMS"

cat "$STAGE/SHA256SUMS"

echo "=== Uploading $TAG/ to ${SF_USER}@frs.sourceforge.net:/home/frs/project/${SF_PROJ}/ ==="
rsync -avPL -e "ssh -o BatchMode=yes" \
  "$STAGE" \
  "${SF_USER}@frs.sourceforge.net:/home/frs/project/${SF_PROJ}/"

echo "Done: https://sourceforge.net/projects/${SF_PROJ}/files/${TAG}/"

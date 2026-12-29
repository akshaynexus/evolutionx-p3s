#!/usr/bin/env bash
# Internal upload step shared by local staging and the isolated CDN relay.
set -euo pipefail
STAGE_ROOT="${1:?Missing stage root}"
RELATIVE="${2:?Missing release directory}"
SF_USER="${SF_USER:-akshaynexus}"
SF_PROJ="${SF_PROJ:-evolutionx-p3s}"
[[ $SF_USER =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ && $SF_PROJ =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ ]] || exit 64
[[ $RELATIVE =~ ^(p3s|p3sks)/v12\.5-([0-9]{8})-(p3s|p3sks)(/kernelsu-next)?$ ]] || exit 64
variant="${BASH_REMATCH[1]}"
date="${BASH_REMATCH[2]}"
[[ $variant == "${BASH_REMATCH[3]}" ]] || exit 64
STAGE="$STAGE_ROOT/$RELATIVE"
[[ -s "$STAGE/SHA256SUMS" && ! -L $STAGE/SHA256SUMS ]] || exit 65
[[ $(realpath -e "$STAGE") == "$(realpath -e "$STAGE_ROOT")/$RELATIVE" ]] || exit 65

# Keep the optional kernel and ordinary ROM sets disjoint. Reject an extra
# file (even hidden), mixed model, or missing check before connecting to FRS.
if [[ $RELATIVE == */kernelsu-next ]]; then
  [[ $date == 20261229 ]] || exit 64
  model=SM-G998B
  if [[ $variant == p3sks ]]; then model=SM-G998N; fi
  expected=(README.txt "$model-$date-restore-boot.zip" "$model-$date-restore-boot.tar"
    "$model-$date-KernelSU-Next.zip" "$model-$date-KernelSU-Next-boot.tar" "$model-$date-KernelSU-Next-boot.img")
else
  expected=("EvolutionX-17.0-$date-$variant-12.5-Unofficial.zip" recovery-vbmeta-odin.tar
    boot.img dtbo.img recovery.img vbmeta.img vendor_boot.img "$variant.json")
fi
(
  cd "$STAGE"
  shopt -s dotglob nullglob
  files=(*)
  (( ${#files[@]} == ${#expected[@]} + 1 )) || exit 65
  for name in "${expected[@]}"; do
    [[ -s $name && -f $name ]] || exit 65
    if [[ $RELATIVE == */kernelsu-next && -L $name ]]; then exit 65; fi
  done
  diff -q <(printf '%s\n' "${expected[@]}" | LC_ALL=C sort) \
    <(cut -c 67- SHA256SUMS | LC_ALL=C sort) >/dev/null || exit 65
  sha256sum --quiet --strict --check SHA256SUMS
)

# Transfer each file directly. FRS can accept a delayed rename batch while
# leaving the release directory empty. A retry must preserve existing files.
remote="${SF_USER}@frs.sourceforge.net:/home/frs/project/${SF_PROJ}"
export RSYNC_RSH="${RSYNC_RSH:-ssh -o BatchMode=yes}"
echo "=== Uploading to SourceForge ==="
upload=(rsync -rtL --relative --timeout=180 --ignore-existing --partial-dir=.partial --no-inc-recursive --info=progress2 --out-format='Sending %n' --outbuf=L)
if [[ -t 1 ]]; then
  "${upload[@]}" "$STAGE_ROOT/./$RELATIVE/" "$remote/"
else
  "${upload[@]}" "$STAGE_ROOT/./$RELATIVE/" "$remote/" | stdbuf -oL tr '\r' '\n'
fi

echo "=== Verifying SourceForge files ==="
changes="$(rsync -rLc --timeout=300 --dry-run --itemize-changes --out-format='%i %n' "$STAGE/" "$remote/$RELATIVE/")"
if [[ -n $changes ]]; then
  printf 'SourceForge has missing or different files in %s\n%s\n' "$RELATIVE" "$changes" >&2
  exit 1
fi
echo "https://sourceforge.net/projects/${SF_PROJ}/files/$RELATIVE/"

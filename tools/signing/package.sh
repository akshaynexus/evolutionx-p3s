#!/usr/bin/env bash
# Run after the target-files build. Every artifact stays local here.
set -euo pipefail
umask 077
repo="$(cd "$(dirname "$0")/../.." && pwd -P)"
variant="${1:?Expected p3s or p3sks}"
case "$variant" in
    p3s) model=SM-G998B; out="$HOME/evox-out" ;;
    p3sks) model=SM-G998N; out="$HOME/evox-out-p3sks" ;;
    *) echo "Expected p3s or p3sks" >&2; exit 2 ;;
esac
export AKCODE_PROGRESS_DEBUG=1
source "$repo/scripts/ak-progress.sh"
evox_ak_build "Evolution X · $model · cnb · Release signing" bash "$repo/tools/signing/package.sh" "$@"
cd "$repo"
android="${EVO_ROOT:-$HOME/builds/evox-cnb}"
keys="${SIGNING_KEYS:-$HOME/.android-certs-evox-p3s}"
out="${SIGNING_OUT:-$out}"
tools="$out/host/linux-x86/bin"
product="$out/target/product/p3s"
source_zip="$product/obj/PACKAGING/target_files_intermediates/lineage_$variant-target_files.zip"
work="${SIGNED_WORK:-$HOME/evox-signed}/$variant"
export TMPDIR="$work/tmp"
mkdir -p "$TMPDIR"
export PATH="$android/prebuilts/jdk/jdk21/linux-x86/bin:$tools:$PATH"
export JAVA_TOOL_OPTIONS="-XX:ActiveProcessorCount=4 -Djava.io.tmpdir=$TMPDIR"
export LC_ALL=C.UTF-8
export EVO_VARIANT="$variant" EVO_BRANCH=cnb
test -s "$source_zip"
exec 9<"$out/.lock"
flock -n 9 || { echo "Android output is busy" >&2; exit 1; }
exec 8<"$work"
flock -n 8 || { echo "Signing is already running" >&2; exit 1; }
name="$(python3 -B -c 'from tools.signing.keys import rom_name, zipfile, sys
with zipfile.ZipFile(sys.argv[1]) as z:
    print(rom_name(z.read("PRODUCT/etc/build.prop").decode()))' "$source_zip")"
[[ $name == *-"$variant"-12.5-Unofficial ]]
rom="$work/$name.zip"
signed="$work/$name-target_files.zip"
signer=(python3 -Bu tools/signing/keys.py --keys "$keys" --android "$android")
if [[ ! -e $signed ]]; then
    echo "Signing Android target files for $model"
    "${signer[@]}" package "$source_zip" "$work" --tools "$tools"
elif [[ ! -e $rom ]]; then
    echo "Packaging OTA for $model"
    "${signer[@]}" ota "$signed" --tools "$tools"
fi
echo "Checking package signatures, images and modules for $model"
python3 -Bu tools/signing/verify_release.py "$rom" "$source_zip" --keys "$keys" --android "$android" --tools "$tools"
python3 -Bu scripts/check_modules.py "$rom" "$product/obj/KERNEL_OBJ/Module.symvers" "$tools/fsck.erofs"
echo "Packaging the 5.10 alpha and 5.4 restore ZIPs for $model"
experiments=("$repo"/out/floppy-510/"$variant"/artifacts/Experimental-*.zip)
[[ ${#experiments[@]} == 1 && -s ${experiments[0]} ]]
stage="$(mktemp -d "$work/kernel.XXXXXX")"
python3 -Bu tools/floppy-510/flashable.py "$variant" --stable "$rom" --experimental "${experiments[0]}" \
    --kernel-build "${FLOPPY_OUT:-$repo/out/floppy-510}/build" --keys "$keys" --android "$android" --tools "$tools" --output "$stage/files"
python3 -Bu tools/signing/publish.py stage "$rom" "$stage/files" --tools "$tools" --keys "$keys"
echo "Verified signed release for $model"

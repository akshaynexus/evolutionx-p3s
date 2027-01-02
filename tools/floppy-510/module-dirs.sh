#!/usr/bin/env bash
# build_image hard-links installed modules into a temporary directory beside
# the partition. Those directories must live on the same private overlay.
set -euo pipefail
[[ -f /experiment/android.sh && "$(stat -f -c %T out/)" == overlayfs ]] || {
    echo "Expected the private Android output overlay" >&2
    exit 2
}
product="$(realpath out)/target/product/p3s"
marker="$HOME/.p3s-module-dirs"
for path in vendor_dlkm/lib/modules vendor_ramdisk/lib/modules recovery/root/lib/modules; do
    dir="$product/$path"
    [[ "$(realpath -m "$dir")" == "$dir" ]]
    mkdir -p "$dir"
    [[ "$(stat -c %d "$dir")" == "$(stat -c %d "$product")" ]]
    if [[ ! -e "$marker" ]]; then
        # Hide inherited 5.4 modules on the first run. Only overlay whiteouts
        # change. Keep the 5.10 install intact for incremental retries.
        find "$dir" -maxdepth 1 -type f \( -name '*.ko' -o -name 'modules.*' \) -delete
        [[ -z "$(find "$dir" -mindepth 1 -print -quit)" ]]
    fi
done
touch "$marker"

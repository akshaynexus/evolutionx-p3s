#!/usr/bin/env bash
# Start one memory-capped build of the unsigned target-files for a variant.
# Prints the systemd unit and log. The unit keeps running after this returns.
set -euo pipefail
variant="${1:?Expected p3s or p3sks}"
repo="$(cd "$(dirname "$0")/../.." && pwd -P)"
case "$variant" in
    p3s) entry=scripts/build.sh ;;
    p3sks) entry=scripts/build-korean.sh ;;
    *) echo "Expected p3s or p3sks" >&2; exit 2 ;;
esac
w="${SIGNED_WORK:-$HOME/evox-signed}"
mkdir -p "$w/tmp"
export EVO_VARIANT="$variant" EVO_BRANCH=cnb EVO_ROOT="${EVO_ROOT:-$HOME/builds/evox-cnb}"
export EVOX_IN_MEM_SCOPE=1 JOBS="${JOBS:-2}" TMPDIR="$w/tmp" AKCODE_PROGRESS_DEBUG=1
export GOMEMLIMIT="${SOONG_GOMEMLIMIT:-17GiB}" GOGC="${SOONG_GOGC:-35}" GOMAXPROCS="$JOBS"
# Blueprint sets its own concurrency from NumCPU, independent of Ninja's -j.
# Spread selected CPUs round-robin across NUMA nodes so Soong does not exhaust
# one node's memory while another node still has gigabytes free.
soong_cpus="${SOONG_CPUS:-8}"
cpus="$(python3 -B -c '
import glob, os, sys
allowed = sorted(os.sched_getaffinity(0))
limit = int(sys.argv[1])
nodes = []
for path in sorted(glob.glob("/sys/devices/system/node/node*/cpulist")):
    group = []
    for part in open(path).read().strip().split(","):
        if not part: continue
        lo, _, hi = part.partition("-")
        group.extend(c for c in range(int(lo), int(hi or lo) + 1) if c in allowed)
    if group: nodes.append(group)
picked = []
while len(picked) < limit and any(nodes):
    for g in nodes:
        if g and len(picked) < limit:
            picked.append(g.pop(0))
print(",".join(map(str, picked or allowed[:limit])))
' "$soong_cpus")"
numa=()
if command -v numactl >/dev/null && [[ $(ls -d /sys/devices/system/node/node[0-9]* 2>/dev/null | wc -l) -gt 1 ]]; then
    numa=(numactl --interleave=all)
fi
# Soong analysis alone can exceed the memory cap. Its bootstrap drops the
# environment, so hand the Go heap limits to it through a private soong.go.
soong="$EVO_ROOT/build/soong/ui/build/soong.go"
grep -Fq 'invocationEnv := make(map[string]string)' "$soong"
soong_mem="${SOONG_GOMEMLIMIT:-18GiB}"
soong_gc="${SOONG_GOGC:-25}"
sed "/invocationEnv := make(map\[string\]string)/a\\
\\tinvocationEnv[\"GOMEMLIMIT\"] = \"$soong_mem\"\\
\\tinvocationEnv[\"GOGC\"] = \"$soong_gc\"" "$soong" >"$w/soong.go.new"
grep -Fq 'invocationEnv["GOMEMLIMIT"]' "$w/soong.go.new"
# Keep the mtime stable so a retry does not rebuild the graph for it.
cmp -s "$w/soong.go.new" "$w/soong.go" || mv "$w/soong.go.new" "$w/soong.go"
export SOONG_INCREMENTAL_ANALYSIS=false
updater="$EVO_ROOT/packages/apps/Updater/app/src/main"
files=(res/values/strings.xml java/org/evolution/updater/data/source/network/UpdatesNetworkDataSource.kt
       java/org/evolution/updater/download/DownloadClient.java)
stage="$(mktemp -d "$w/updater.XXXXXX")"
(cd "$updater" && cp --parents "${files[@]}" "$stage/")
patch --batch --fuzz=0 --silent -d "$stage" -p1 < "$repo/tools/signing/updater.patch"
mounts=(--ro-bind "$w/soong.go" "$soong")
for file in "${files[@]}"; do
    mounts+=(--ro-bind "$stage/$file" "$updater/$file")
done
# The ROM name takes the local date. Set BUILD_DAY to replace an already
# published day, which the CDN never overwrites.
if [[ -n ${BUILD_DAY:-} ]]; then
    [[ $BUILD_DAY =~ ^20[0-9]{6}$ ]] || { echo "BUILD_DAY must be YYYYMMDD" >&2; exit 2; }
    version="$EVO_ROOT/vendor/lineage/config/version.mk"
    sed "s/\$(shell date +%Y%m%d)/$BUILD_DAY/g" "$version" >"$w/version.mk.new"
    [[ $(grep -c -- "-$BUILD_DAY" "$w/version.mk.new") -ge 2 ]] || { echo "Could not set the build day" >&2; exit 1; }
    cmp -s "$w/version.mk.new" "$w/version.mk" || mv "$w/version.mk.new" "$w/version.mk"
    mounts+=(--ro-bind "$w/version.mk" "$version")
fi
log="$(mktemp "$w/$variant-build.XXXXXX")"
unit="evox-signed-$variant-${log##*.}"
args=()
for name in $(compgen -e); do
    case "$name" in
        AKCODE_PROGRESS*|AKCODE_TERMINAL_ID|AKCODE_THREAD_ID|T3CODE_PROGRESS*|T3CODE_TERMINAL_ID|T3CODE_THREAD_ID|T3CODE_HOST|T3CODE_PORT|EVO_VARIANT|EVO_ROOT|EVO_BRANCH|EVOX_IN_MEM_SCOPE|JOBS|TMPDIR|TZ|PATH|SOONG_INCREMENTAL_ANALYSIS|GOMEMLIMIT|GOGC|GOMAXPROCS) args+=("--setenv=$name") ;;
    esac
done
systemd-run --user --collect --quiet --unit="$unit" --working-directory="$repo" --service-type=exec \
    --property=MemoryHigh=infinity --property="MemoryMax=${SIGNING_MEMORY_MAX:-30G}" \
    --property="MemorySwapMax=${SIGNING_SWAP_MAX:-2G}" \
    --property=OOMScoreAdjust=1000 --property="StandardOutput=append:$log" \
    --property=StandardError=inherit "${args[@]}" \
    /usr/bin/taskset -c "$cpus" "${numa[@]}" /usr/bin/bash -c '
        rc=0
        bwrap --die-with-parent --bind / / --dev-bind /dev /dev "${@:3}" -- bash "$1" target-files || rc=$?
        echo "$rc" >"$2"
        exit "$rc"' _ "$entry" "$log.exit" "${mounts[@]}"
printf '%s\n%s\n' "$unit" "$log"

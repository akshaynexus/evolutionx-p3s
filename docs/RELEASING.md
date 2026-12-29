# Stable Android 17 releases

The stable server at [evolutionx.appaiproxy.com](https://evolutionx.appaiproxy.com/) serves unofficial Evolution X 12.5 (`cnb`, Android 17, SDK 37). QPR2 development stays in the separate `cnb-q2` tree.

| Phone | Build variant | Samsung product | Default product directory | New SourceForge and R2 prefix |
| --- | --- | --- | --- | --- |
| SM-G998B or SM-G998B/DS | `p3s` | `p3sxxx` | `out/target/product/p3s` | `p3s/v12.5-YYYYMMDD-p3s/` |
| SM-G998N, Korea | `p3sks` | `p3sksx` | `out-p3sks/target/product/p3s` | `p3sks/v12.5-YYYYMMDD-p3sks/` |

Both products use `PRODUCT_DEVICE=p3s`. The [Korean device definition](https://github.com/EvolutionXS21UE/device_samsung_p3s/blob/463884cbc7b5ca6be252b7bb0b85060ad62142ce/lineage_p3sks.mk) selects a different model, one SIM slot, Korean vendor files and stock DTBO. The Android Updater reads the system model to choose the feed. Check model assertions in recovery as well, including for manual installs.

## Output storage

If `out` links to an SSD directory such as `/ssd/evox-out`, a fresh Korean build selects `/ssd/evox-out-p3sks` alongside it. The scripts reuse an existing `/ssd/evox-ccache` and respect an existing `out-p3sks` directory or link. They leave previous outputs in place.

For a new pair of trees, set `OUT_DIR_COMMON_BASE` to a storage directory such as `/ssd/android`. An `evox-cnb` checkout then uses `/ssd/android/evox-cnb` and `/ssd/android/evox-cnb-p3sks`. The release script builds one phone at a time and prints the resolved paths. Check free space for both trees before a clean build. A single build can use an explicit `OUT_DIR`, and `CCACHE_DISK` overrides the disk cache location.

### Reuse international compiler outputs on Linux

Keep the Android working tree, compiler cache and output directories on the SSD. Soong scans source directories before compilation. Keep each output tree on a single filesystem so Android can atomically rename generated files from `soong/.temp` into `soong/.intermediates`. Use `findmnt -T` on the resolved directories to check physical storage.

When a successful international build already uses `out/` in the same stable checkout, the first Korean build can reuse its common intermediates. This requires Bubblewrap, util-linux and a filesystem with [copy-on-write file cloning](https://btrfs.readthedocs.io/en/latest/Reflink.html). An `out` symlink to an SSD works. Leave `OUT_DIR` and `OUT_DIR_COMMON_BASE` unset for this mode.

```bash
export EVO_ROOT="$HOME/builds/evox-cnb"
EVOX_REUSE_P3S=1 ./scripts/release.sh build p3sks
```

The helper locks the donor during the copy and refuses to overwrite existing Korean output. It clones common compiler files and Siso state into a separate directory. Device, vendor and kernel intermediates, the installed product and final images start empty. A private mount lets Siso see the same relative `out/` paths. The original international tree stays read-only in that mount. Budget space for new or changed files and packaging.

Subsequent `./scripts/release.sh build p3sks` calls detect the marked directory and reuse it. For a prepared tree, `bash scripts/build-korean.sh boot` uses the same layout for boot images. Use the ordinary build command for an existing unmarked tree. Compare final Siso step counts and the [critical path in soong.log](https://android.googlesource.com/platform/build/soong/+/master/docs/perf.md) when measuring a change. The initial target estimate may fall during dependency checks.

## Build

From this repository select the stable source directory and sync once. Use a clean source tree for a new sync and keep any local Android tree changes backed up.

```bash
export EVO_BRANCH=cnb
export EVO_ROOT="$HOME/builds/evox-cnb"
./scripts/sync.sh
./scripts/release.sh build both
```

With an existing synced tree, skip sync. Use `build p3s` or `build p3sks` for a single target. The script applies the matching patches, builds sequentially and verifies each full ZIP. It leaves the outputs local. Set `BASE_DIR` to choose a parent for the firmware and artifact directories. For `both`, leave per-variant paths and lunch targets unset.

The international build uses the existing SM-G998B vendor repositories. The Korean build stages private files under `vendor/samsung/p3sks` from Samsung KOO firmware with AP/BL `G998NKSSCHZA9` and CP `G998NKOSCHZA5`. Allow space for the stock download, extraction and a second Android output tree. See [Korean device preparation](https://github.com/EvolutionXS21UE/device_samsung_p3s/blob/463884cbc7b5ca6be252b7bb0b85060ad62142ce/korea/README.md) for the stock file checks. Keep stock dumps, signing keys and build outputs private.

The common device tree installs `vendor/lib64/libsn100u_fw.so` once, selecting the NFC firmware for the requested model. If you previously staged Korean files and run `build.sh` directly, run `EVO_VARIANT=p3sks ./scripts/fetch-and-extract-blobs.sh` first. It upgrades the original generated `Android.bp` with a numbered backup and stops if it finds local edits. The release script already runs this step.

The [optional Ultra Fox build](ULTRAFOX.md) uses its own checkout and output directories. Keep its files out of the release staging directory, OTA metadata and default recovery packages. Its recovery kernel and source record differ from the ROM's.

## Phone checks

Include the [December 24 follow-up checks](HARDWARE_STATUS.md#december-24-follow-up) for adaptive brightness, hotspot joins, battery, call audio and wired and wireless projection. Record the variant and build date with the results.

1. Inspect the ZIP metadata and the beginning of `META-INF/com/google/android/updater-script`. Verify that model checks precede partition writes. In recovery confirm `ro.boot.em.model` and `ro.boot.bootloader` on each target. Check the Korean baseband separately. Verify DTBO compatibility, encrypted data access, cold boot, SELinux enforcing, SIM count, calls, SMS, IMS, data, NFC, fingerprint and cameras before distributing a Korean build.
2. On the bundled kernel, forget the network and connect to a 5 GHz WPA3-Personal-only AP with protected management frames required. Confirm SAE, IP connectivity, reconnect after a reboot, and test WPA2/WPA3 transition and WPA2 on 2.4 and 5 GHz. Test a non-DFS channel first, then the reporter's original channel. Check `adb shell cmd wifi status`. If association fails, review a redacted Wi-Fi log for `nl80211`, `SAE` or `-22`. Keep passwords, SSIDs and MAC addresses private.
3. On a test phone already running the new Updater, check for a newer build, read the notes, pause and resume the download, then verify installation through recovery and boot with data intact. A current build should show no update. The December 24 and 26 builds need [one manual upgrade](INSTALL.md#updating-later).

## Publish

The December 26 and [December 28 releases](https://sourceforge.net/projects/evolutionx-p3s/files/p3s/v12.5-20261228-p3s/) use the same public Android test key. Its signature can check compatibility but cannot establish who created an update. Plan a migration to privately controlled release keys and test the trust transition in both the running system and recovery. Never disable signature checks. See [Android build signing](https://source.android.com/docs/core/ota/sign_builds).

1. Write release notes in `ota/changelogs/p3s.txt` or `ota/changelogs/p3sks.txt`. Put the ZIP's eight-digit date on the first line. The Korean channel stays empty until a tested release is explicitly published.
2. Configure SourceForge SSH access for `SF_USER` (default `akshaynexus`). For OTA publication use Python 3.11+ with `boto3>=1.40` and either use the [login keyring](CDN.md#save-access-once) with `EVO_CDN_KEYRING=1` or export `CLOUDFLARE_ACCOUNT_ID`, `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` from a secret manager. Use an [R2 object read/write key](https://developers.cloudflare.com/r2/api/tokens/) scoped to `evolutionx-p3s-cnb`. Routine releases need no DNS or Workers credentials.
3. Choose the tested variant. Use `both` only when both builds are ready. Each channel publishes independently.

```bash
./scripts/release.sh verify p3s
./scripts/release.sh publish p3s
```

For SourceForge alone use `./scripts/release.sh sourceforge both`. To inspect staging without contacting SourceForge, pass the matching tag and product directory to `scripts/upload-sourceforge.sh` followed by `--stage` and a fresh directory. Staging links the existing files and builds the Odin tar and checksum list.

The SourceForge uploader skips existing names and compares remote file contents to the staged release with a read-only rsync checksum pass. A retry can fill missing files. If a file already exists with different bytes, inspect the remote release before proceeding. The script leaves that file untouched and stops before promoting the OTA feed.

Publication uploads each variant's bundle to SourceForge, verifies ranged reads, then uploads a single ZIP to R2 in four concurrent 32 MiB parts. The publisher checks the primary download before conditionally replacing that device's feed object. It rejects rollbacks, incremental packages, mismatched models and changed bytes under an existing filename. If SourceForge is still replicating, retry only the R2 step after it finishes.

```bash
(
  export EVO_VARIANT=p3s  # Choose p3sks for a Korean release.
  source scripts/branch-config.sh || exit 1
  ./scripts/ota.py "$OUT_PROD" --publish
)
```

The original December 26 international ZIP keeps its pre-existing path and is pinned by SHA-256. New releases always have a variant prefix. Keep older ZIPs available for downloads already in progress. Remove unreferenced releases deliberately after checking retention and account usage.

## Update service

The read-only Worker maps a single private R2 record per device to the [Evolution X](https://github.com/Evolution-X/packages_apps_Updater/blob/cnb/README.md) and [LineageOS](https://github.com/LineageOS/android_packages_apps_Updater#server-requirements) response formats. These endpoints serve Evolution X packages only.

| View | International | Korean |
| --- | --- | --- |
| Downloads | [p3s](https://evolutionx.appaiproxy.com/p3s) | [p3sks](https://evolutionx.appaiproxy.com/p3sks) |
| Evolution X | [p3s.json](https://evolutionx.appaiproxy.com/builds/p3s.json) | [p3sks.json](https://evolutionx.appaiproxy.com/builds/p3sks.json) |
| Release notes | [p3s.txt](https://evolutionx.appaiproxy.com/changelogs/p3s.txt) | [p3sks.txt](https://evolutionx.appaiproxy.com/changelogs/p3sks.txt) |
| LineageOS format | [p3s builds](https://evolutionx.appaiproxy.com/api/v2/devices/p3s/builds) | [p3sks builds](https://evolutionx.appaiproxy.com/api/v2/devices/p3sks/builds) |

The private [APAC bucket](https://developers.cloudflare.com/r2/reference/data-location/) and Worker are already deployed. For site changes, follow the [Worker test and deployment guide](CDN.md#check-and-deploy-the-site). Keep the bucket private, the Worker on the custom hostname and the preview URLs disabled.

Browsers can fetch a complete file. The Updater runs four 8 MiB ranges in parallel, writes a contiguous prefix for resume and retries a failed range at the same path on SourceForge. Aligned blocks share the [local Cloudflare cache](https://developers.cloudflare.com/workers/runtime-apis/cache/). Check `X-OTA-Cache` on a repeated aligned range. Metadata always bypasses the cache.

One 3.07 GB ZIP costs an estimated $0 while the account remains within [R2 Standard's free allowances](https://developers.cloudflare.com/r2/pricing/). Three such ZIPs take about 9.22 GB before any other objects. A complete update uses 367 Worker requests and up to 734 R2 reads before retries and feed checks. [Workers Free](https://developers.cloudflare.com/workers/platform/limits/) permits 100,000 requests per day across the account, about 272 downloads before other traffic. Check daily usage before a large release. A direct SourceForge link remains available if the Worker hits its daily quota.

## Tests

```bash
python3 -m unittest discover -s tests -v
node tests/ota-worker.test.mjs
python3 tests/p3s-config.py
python3 tests/sae-offload.py
python3 tests/ssp-path.py
./tests/download.sh
python3 -B "$EVO_ROOT/device/samsung/p3s/korea/test_variant.py"
```

Set `EVO_ROOT` to the patched Android source directory for the last five commands. The configuration, SAE and SSP tests work on both profiles. They check panel calibration, framework brightness interpolation, mixer routes, power hints, keystore declarations, camera overlays, the kernel SAE attribute gate and SSP resource cleanup. Run the downloader and Korean staging tests on the patched stable tree. The brightness and downloader tests need a host JDK. The downloader test uses simulated HTTPS responses.

After building, run `atest FrameworksTelephonyTests:com.android.internal.telephony.data.PhoneSwitcherTest` from the configured Android tree on a dedicated test device. Include the [physical SIM, camera and keystore checks](HARDWARE_STATUS.md#december-24-gapps-logs-on-sm-g998b) in the hardware pass. Record the build, model, firmware and app versions alongside a reviewed `scripts/check_device.py` summary. Avoid sharing raw dumps or certificate data.

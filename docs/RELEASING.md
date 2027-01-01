# Stable Android 17 releases

For new releases, follow the [private signing and publication procedure](../tools/signing/README.md) after preparing the Android tree. The default download pages use the signed catalog. The signed Updater and files use `signed/`. The ordinary `release.sh build` and legacy publishing commands below produce test-key builds for the older channel. Keep those files and feeds separate.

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

The December Updater trusts a public Android test key and rejects the new signer. Keep the channels separate and recommend the [clean install procedure](INSTALL.md#switch-to-the-privately-signed-build) until a data-preserving migration has passed phone testing. See [Android build signing](https://source.android.com/docs/core/ota/sign_builds). Never disable signature, model or rollback checks.

The December 29 international and Korean releases are available on the [CDN](https://evolutionx.appaiproxy.com/) and [SourceForge](https://sourceforge.net/projects/evolutionx-p3s/files/). The [SM-G998N Beta report](HARDWARE_STATUS.md#december-29-releases) confirms boot and routine use at WQHD+. Verify resolution changes on both models before marking the display fix as working on hardware.

### Prepare and verify

1. Write release notes in `ota/changelogs/p3s.txt` and/or `ota/changelogs/p3sks.txt`. Put the eight-digit ZIP date on the first line. Confirm the model and firmware, verify the original unmodified kernel and test the [phone checks](#phone-checks).
2. Set `EVO_ROOT` to the stable checkout and select `p3s`, `p3sks` or `both`. The release command checks every selected variant before uploading. Use Python 3.11+, the Android host tools including `fsck.erofs` and `check_ota_package_signature`, `boto3>=1.40` and [stored credentials](CDN.md#save-access-once).
3. Run `./scripts/release.sh verify both`. Review model guards, recovery trust, standalone image payloads and the kernel/module report. Stop on missing, incompatible, stale or unindexed modules. Rebuild only the affected product’s kernel and partition staging in a clean output tree when necessary. The shared Make patch prunes stale module files for both branch profiles.
4. To inspect a release locally, run `./scripts/upload-sourceforge.sh v12.5-YYYYMMDD-p3s /path/to/product/p3s --stage /path/to/new-staging`. The command assembles a model subfolder and never uploads. Keep the original outputs available while inspecting the symbolic links. Review `SHA256SUMS` and save it under `ota/checksums/<tag>.sha256` to pin the exact file set before release.

The December 29 international ZIP has [unindexed older modules](HARDWARE_STATUS.md#december-29-releases). The new check rejects them for future publication. The current releases remain immutable. A local stage of those exact historical bytes can still reproduce both manifests.

### Transfer only an authorized release

Set `EVO_CDN_KEYRING=1` when using the local vault. Configure the SourceForge project key in your SSH agent or a dedicated local SSH configuration. Verify the host identity before enabling non-interactive access. The default project is `evolutionx-p3s` and uploader is `akshaynexus`. Run **one** action.

| Command | Effect |
| --- | --- |
| `./scripts/release.sh cdn both` | Upload the complete CDN sets and promote each verified feed. Keep any previously verified mirror for the same ZIP. |
| `./scripts/release.sh sourceforge both` | Mirror local files with authenticated rsync and verify remote checksums. Leave update feeds untouched. |
| `./scripts/release.sh publish both` | Publish both CDN sets first. After each SourceForge copy passes verification, advertise its mirror on the corresponding feed. |

Replace `both` with a single model when appropriate. Uploads run sequentially by model and file. R2 can send parallel 32 MiB parts of the active file. Adjust `EVO_R2_WORKERS` from 1 through 16 (default 4). The uploader reads one sequential stream and checks the SHA-256 of the transmitted parts before completing the object. An existing object must match the reviewed size and SHA-256 metadata. A conflicting object or failed remote check stops promotion. Release ZIPs, recovery files, partition images, metadata and checksums each have immutable paths. The December 26 ZIP retains its legacy CDN path.

A release contains nine files under `<variant>/<tag>/`. The archived JSON is a snapshot with an empty mirrors list. Only the live feed gains a verified mirror and `cdn_files` flag. The publisher uses a conditional R2 write to avoid overwriting a concurrent feed change. It checks public availability with HTTP HEAD. SourceForge retries skip existing names and use a read-only rsync checksumming pass to catch different bytes at the same size. If a verified upload was interrupted before promotion, rerun the same authorized action after checking its status. Confirm the public mirror has propagated first.

AK Code uses the [pinned Rust reporter](../AGENTS.md) for redirected jobs. The active filename, whole-transfer percentage, speed and ETA appear together. A 100% byte counter can precede the remote checksum check. Wait for the final command result.

### Optional KernelSU files

Follow the [BOOT-only procedure](KERNELSU.md) using the exact reviewed ROM. A regular ROM release never includes these files. For a separately approved optional release, `python3 -B tools/kernelsu-next/release.py review p3s out/optional --source out/ksu-p3s` prints the proposed catalog record. Review signatures, rollback and host simulation before recording hashes in `ota/kernelsu.json`. The Worker serves only those paths. Do not replace bytes at published URLs.

```bash
python3 -B tools/kernelsu-next/release.py stage p3s out/optional --source out/ksu-p3s
python3 -B tools/kernelsu-next/release.py check p3s out/optional
```

The separate `cdn` and `sourceforge` actions accept the same model and staging root as `check`. Use `scripts/ak-progress.sh` around each transfer. Upload the CDN set first, then the same bytes to SourceForge. Deploy the reviewed Worker after the files are verified. Use the `headers` action to check both public hosts. Repeat separately for `p3sks`. A normal ROM update replaces BOOT.

For an explicitly approved off-host transfer of a regular ROM, see the [private relay](../tools/sourceforge-relay/README.md). Using local staging is the default. The relay has no permanent deployment or credential.

## Update service

The [signed catalog](../ota/signed.json) supplies the default downloads and signed Updater feeds. For December builds, the Worker maps a separate R2 record per device to the [Evolution X](https://github.com/Evolution-X/packages_apps_Updater/blob/cnb/README.md) and [LineageOS](https://github.com/LineageOS/android_packages_apps_Updater#server-requirements) response formats. These endpoints serve Evolution X packages only.

| View | International | Korean |
| --- | --- | --- |
| Downloads | [p3s](https://evolutionx.appaiproxy.com/p3s) | [p3sks](https://evolutionx.appaiproxy.com/p3sks) |
| Signed Updater | [p3s.json](https://evolutionx.appaiproxy.com/signed/p3s.json) | [p3sks.json](https://evolutionx.appaiproxy.com/signed/p3sks.json) |
| Signed release notes | [p3s.txt](https://evolutionx.appaiproxy.com/signed/changelogs/p3s.txt) | [p3sks.txt](https://evolutionx.appaiproxy.com/signed/changelogs/p3sks.txt) |
| December archive | [p3s](https://evolutionx.appaiproxy.com/archive/p3s) | [p3sks](https://evolutionx.appaiproxy.com/archive/p3sks) |
| December Updater | [p3s.json](https://evolutionx.appaiproxy.com/builds/p3s.json) | [p3sks.json](https://evolutionx.appaiproxy.com/builds/p3sks.json) |
| December release notes | [p3s.txt](https://evolutionx.appaiproxy.com/changelogs/p3s.txt) | [p3sks.txt](https://evolutionx.appaiproxy.com/changelogs/p3sks.txt) |
| December LineageOS format | [p3s builds](https://evolutionx.appaiproxy.com/api/v2/devices/p3s/builds) | [p3sks builds](https://evolutionx.appaiproxy.com/api/v2/devices/p3sks/builds) |

The private [APAC bucket](https://developers.cloudflare.com/r2/reference/data-location/) and Worker are already deployed. For site changes, follow the [Worker test and deployment guide](CDN.md#check-and-deploy-the-site). Keep the bucket private, the Worker on the custom hostname and the preview URLs disabled.

Browsers can fetch a complete file. The Updater runs four 8 MiB ranges in parallel, writes a contiguous prefix for resume and retries a failed range at the same path on SourceForge. Aligned blocks share the [local Cloudflare cache](https://developers.cloudflare.com/workers/runtime-apis/cache/). Check `X-OTA-Cache` on a repeated aligned range. Metadata always bypasses the cache.

Check the account’s [Worker usage](https://developers.cloudflare.com/workers/platform/limits/) and [R2 usage](https://developers.cloudflare.com/r2/pricing/) before a large release. A single update can use hundreds of HTTP requests. The [SourceForge folders](https://sourceforge.net/projects/evolutionx-p3s/files/) provide a fallback independent of the site.

## Tests

```bash
python3 -m unittest discover -s tests -v
node tests/ota-worker.test.mjs
node tests/relay-worker.test.mjs
python3 tests/p3s-config.py
python3 tests/exynos-resolution.py
python3 tests/exynos-otg.py
python3 tests/sae-offload.py
python3 tests/ssp-path.py
./tests/download.sh
python3 -B "$EVO_ROOT/device/samsung/p3s/korea/test_variant.py"
```

Set `EVO_ROOT` to the patched Android source directory for the device tests. The configuration, resolution, SAE and SSP tests work on both profiles. The resolution test uses a host C++17 compiler to exercise the patched composer and kernel mode selection. The other three check panel calibration, framework brightness interpolation, mixer routes, power hints, keystore declarations, camera overlays, the kernel SAE attribute gate and SSP resource cleanup. Run the downloader and Korean staging tests on the patched stable tree. The brightness and downloader tests need a host JDK. The downloader test uses simulated HTTPS responses.

The OTG test compiles the Samsung notification functions with a host C compiler. It checks that a host event reaches the notifier after an AOSP boot without a Samsung policy update. To reproduce the [5.10 comparison](HARDWARE_STATUS.md#floppykernel-20-and-linux-510), run `python3 tests/exynos-otg.py --compare /path/to/flop_exynos2100_kernel-5.10` against the linked revision. The optional comparison simulates notification delivery only.

After building, run `atest FrameworksTelephonyTests:com.android.internal.telephony.data.PhoneSwitcherTest` from the configured Android tree on a dedicated test device. Include the [physical SIM, camera and keystore checks](HARDWARE_STATUS.md#december-24-gapps-logs-on-sm-g998b) in the hardware pass. Record the build, model, firmware and app versions alongside a reviewed `scripts/check_device.py` summary. Avoid sharing raw dumps or certificate data.

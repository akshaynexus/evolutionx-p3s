# Evolution X Android 17 (`cnb` and `cnb-q2`) for Samsung Galaxy S21 Ultra Exynos (`p3s`)

> **Experimental branch** · [FloppyKernel 2.0 on Linux 5.10.276](tools/floppy-510/README.md) for the Global and Korean S21 Ultra. The port includes USB OTG and fingerprint driver changes that need phone testing. Use the dedicated build commands linked here. Normal builds and published downloads still use 5.4.305.

Reproducible manifests, forward-ported Android 17 / Evolution X patches, curated configs, and turnkey GCP / local build scripts for building a native, device-specific **Evolution X 12.5 or 12.6 QPR2** ROM for the **Samsung Galaxy S21 Ultra 5G Exynos** (`SM-G998B` / `SM-G998B/DS`, codename `p3s`, SoC Exynos 2100 / `universal2100`).

> **Repository boundary:** This repository contains **only** manifests, patches, open-source configs/HAL shims, scripts, and documentation. **No proprietary Samsung blobs, stock FUS firmware, ROM ZIPs, images, `out/` trees, or signing keys are ever committed.**

## Latest downloads · January 4, 2027

| Download Mode model | Signed ROM, recovery, vbmeta and install guide |
| --- | --- |
| SM-G998B or SM-G998B/DS | [Global · p3s](https://evolutionx.appaiproxy.com/p3s) |
| SM-G998N | [Korean · p3sks](https://evolutionx.appaiproxy.com/p3sks) |

The December builds used publicly available Android test keys. Their Updater cannot verify the new signing key and stays on its existing channel. A migration that preserves data has yet to be tested. We recommend a clean install of the privately signed release. **A clean install erases phone data.** Back up files and authenticator codes off the phone before starting.

Follow the [key migration guide](docs/INSTALL.md#switch-to-the-privately-signed-build). The signed Updater checks a separate feed for future releases. The January 4 build restores upstream Evolution X Play Integrity spoofing defaults (dropping the local keystore ID-error patches and `ro.evolution.spoof.{pif,trickystore}=false` device opt-outs) on top of the January 3 Linux 5.4.305 base (LineageOS `ImsStack` VoLTE with Samsung radio library fixes, WPA3 / 5 GHz channel 149 hotspot support, FHD+ display fix, and late fingerprint device permissions). Optional [KernelSU Next](docs/KERNELSU.md#private-key-builds) (with `debloat-module.zip` for removing system apps), optional [UltraFox (OrangeFox) recovery](docs/ULTRAFOX.md), and the Linux 5.10 alpha (with Broadcom WPA3 `SAE_OFFLOAD` and Exynos SSP fixes ported from 5.4), each with a restore ZIP, are on each model’s page. Earlier dated signed folders stay directly reachable under `signed/<device>/v12.5-YYYYMMDD-<device>/`. Evolution X Recovery installs ZIPs without a signature check, as upstream does; the Updater still verifies over-the-air updates. **January 3 booted cleanly on physical SM-G998B under Enforcing SELinux; January 4 phone testing is pending on both models.**

## Select the Android 17 release

| `EVO_BRANCH` | Evolution X | Lunch target | Status |
| --- | --- | --- | --- |
| `cnb` (default) | 12.5 | `lineage_p3s-cp2a-userdebug` | SM-G998B / DS and SM-G998N Beta |
| `cnb-q2` | 12.6 QPR2 | `lineage_p3s-cp4a-userdebug` | Primary development branch. Full build and device validation pending |

For QPR2, run the following in a fresh shell with no previous `EVO_ROOT`, `LUNCH_TARGET` or output overrides. The scripts use a separate `evox-cnb-q2` tree, cache, firmware workspace and artifact directory.

```bash
export EVO_BRANCH=cnb-q2
./scripts/sync.sh
./scripts/apply-patches.sh
./scripts/build.sh all
```

For the cloud pipeline use `EVO_BRANCH=cnb-q2 ./scripts/gcp-full-build.sh` after setup. Collect QPR2 outputs from `/mnt/disks/build/evox-p3s-artifacts-q2` on the SSD-backed VM. In a fresh shell the default remains `cnb`. See [branch selection and pinned dependencies](docs/BRANCH_EVALUATION.md) for the exact upstream revisions, compatibility checks and limitations.

## Released cnb target

| Property | Value |
| --- | --- |
| Device | Samsung Galaxy S21 Ultra 5G Exynos (`SM-G998B` / `SM-G998B/DS`) |
| Codename | `p3s` (Exynos 2100 / `universal2100`, ARM64) |
| ROM Base | Evolution X `cnb` (`android-17.0.0_r1` / LineageOS 24.0 / `cp2a`, EvoX 12.5) |
| Build Target | `lunch lineage_p3s-cp2a-userdebug` && `m evolution` |
| Kernel | **FloppyKernel `5.4.305`** (`FlopKernel-Series/flop_exynos2100_kernel`, Vanilla) + Android 17 VINTF level-7 configs, `CONFIG_CFI_CLANG`, narrow `__nocfi` initcall dispatch, `sched_feat_keys` export |
| IMS / Calling | Open-source **VoLTE & VoWiFi**: LineageOS `ImsStack` + `ImsMedia` + `CarrierSettings` + `Iwlan` + `QualifiedNetworksService` (`cnb`; untested on S21 Ultra). `cnb-q2` keeps `krazey/ims` `PhhIms` |
| Stock Firmware Base | Official Samsung FUS `G998BXXSJHZC2` (fetched via `scripts/samfirm.py`) |

See [`docs/BRANCH_EVALUATION.md`](docs/BRANCH_EVALUATION.md) for the two build profiles, [`docs/BUILD_REPORT.md`](docs/BUILD_REPORT.md) + [`artifacts-SHA256SUMS`](artifacts-SHA256SUMS) for the verified build report & checksums, [`docs/HARDWARE_STATUS.md`](docs/HARDWARE_STATUS.md) for subsystem & verification status, and [`docs/INSTALL.md`](docs/INSTALL.md) for step-by-step installation instructions.

## Standalone Device, Kernel, Hardware & Vendor Trees (`EvolutionXS21UE`)

All device, common, kernel, hardware, sepolicy, and vendor trees are maintained as proper standalone forks (branches `cnb` and `cnb-q2`, preserving upstream commit history and authorship) under **[`github.com/EvolutionXS21UE`](https://github.com/EvolutionXS21UE)** with `evolution.dependencies` configured for `breakfast p3s`:

- **Device (`p3s`):** [`EvolutionXS21UE/device_samsung_p3s`](https://github.com/EvolutionXS21UE/device_samsung_p3s)
- **Common (`universal2100-common`):** [`EvolutionXS21UE/device_samsung_universal2100-common`](https://github.com/EvolutionXS21UE/device_samsung_universal2100-common)
- **Kernel (FloppyKernel `5.4.305`):** [`EvolutionXS21UE/kernel_samsung_universal2100`](https://github.com/EvolutionXS21UE/kernel_samsung_universal2100)
- **Hardware (`hardware/samsung`):** [`EvolutionXS21UE/hardware_samsung`](https://github.com/EvolutionXS21UE/hardware_samsung)
- **Exynos EPIC HAL:** [`EvolutionXS21UE/hardware_samsung_slsi-linaro_exynos`](https://github.com/EvolutionXS21UE/hardware_samsung_slsi-linaro_exynos)
- **SLSI Sepolicy:** [`EvolutionXS21UE/device_samsung_slsi_sepolicy`](https://github.com/EvolutionXS21UE/device_samsung_slsi_sepolicy)
- **Vendor (`p3s` — `G998BXXSJHZC2`):** [`EvolutionXS21UE/vendor_samsung_p3s`](https://github.com/EvolutionXS21UE/vendor_samsung_p3s)
- **Vendor (`universal2100-common`):** [`EvolutionXS21UE/vendor_samsung_universal2100-common`](https://github.com/EvolutionXS21UE/vendor_samsung_universal2100-common)

Both profiles sync the Samsung forks from their pinned local manifests. The framework already includes the Gboard null-window fix on each branch. [The disabled physical SIM fix](https://github.com/Evolution-X/frameworks_opt_telephony/pull/3) still applies via `scripts/apply-patches.sh`, which skips a patch when the change is already present.

## December archive · Public test keys

**December 29, 2026 · Unofficial Evolution X 12.5 · Android 17 · GApps.** Both builds use public Android test keys.

- **Korean Beta (SM-G998N)** booted cleanly and worked well at WQHD+ in the [XDA test](https://xdaforums.com/t/rom-17-unofficial-p3s-evolution-x-12-5-for-samsung-galaxy-s21-ultra-5g-exynos.4815060/post-90884843). Keep the default 1440p resolution. Switching to FHD+ can leave only one corner usable. Flashing FloppyKernel 2.0 (5.10) restored full-screen FHD+ for that tester but broke fingerprint and USB OTG.
- **International (SM-G998B / DS)** users reported working LTE and 5G data, Wi-Fi, hotspot sharing, cameras, fingerprint unlock, Bluetooth pairing and audio on earlier builds. See [what works and what still needs testing](docs/HARDWARE_STATUS.md#december-29-releases) before installing.

| Model | ROM, images and guide | SourceForge | Release notes |
| --- | --- | --- | --- |
| SM-G998B or SM-G998B/DS | [Global · p3s](https://evolutionx.appaiproxy.com/archive/p3s) | [All Global files](https://sourceforge.net/projects/evolutionx-p3s/files/p3s/v12.5-20261229-p3s/) | [Changes](ota/changelogs/p3s.txt) |
| SM-G998N | [Korean · p3sks](https://evolutionx.appaiproxy.com/archive/p3sks) | [All Korean files](https://sourceforge.net/projects/evolutionx-p3s/files/p3sks/v12.5-20261229-p3sks/) | [Changes](ota/changelogs/p3sks.txt) |

Check the model in Samsung Download Mode. Never mix files across variants. The international December 24 and 26 releases need a [manual upgrade](docs/INSTALL.md#updating-later). December 28 can use the unofficial Updater. Use the first-install guide for the Korean Beta. Read the [installation and rollback instructions](docs/INSTALL.md) and [test results](docs/HARDWARE_STATUS.md#december-29-releases). Both releases ship unrooted. See the [Magisk procedure](docs/INSTALL.md#optional-root) and [KernelSU Next BOOT-only build and rollback guide](docs/KERNELSU.md) for experimental options.

See the [private signing guide](tools/signing/README.md) for new releases and the [release guide](docs/RELEASING.md) for the Android 17 `cnb` build setup.


## Fast Cloud Build on GCP (Recommended — ~30–45 min end-to-end)

### 1. Create a high-CPU Spot VM with Local NVMe SSDs

```bash
gcloud compute instances create evox-p3s-builder \
  --zone=us-central1-a \
  --machine-type=c3-standard-88 \
  --provisioning-model=SPOT \
  --instance-termination-action=STOP \
  --image-family=ubuntu-2404-lts-amd64 \
  --image-project=ubuntu-os-cloud \
  --boot-disk-size=50GB \
  --local-ssd=interface=NVME \
  --local-ssd=interface=NVME
```

*(2× 375 GB Local NVMe SSDs = 750 GB RAID-0 scratch space, 88 vCPUs, 352 GB RAM. `n2-standard-64` with 2× Local NVMe also works great.)*

### 2. SSH in, clone this repo, bootstrap, and run the full build

```bash
gcloud compute ssh evox-p3s-builder --zone=us-central1-a

git clone https://github.com/akshaynexus/evolutionx-p3s.git
cd evolutionx-p3s

./scripts/gcp-setup.sh        # installs deps, repo, git-lfs, ccache; mounts NVMe RAID-0 at /mnt/disks/build
./scripts/gcp-full-build.sh   # sync -> apply patches -> fetch G998BXXSJHZC2 blobs -> m evolution + recovery + images
```

### 3. Download final build artifacts & stop/delete the VM

```bash
gcloud compute scp --recurse \
  evox-p3s-builder:/mnt/disks/build/evox-p3s-artifacts ./evox-p3s-artifacts \
  --zone=us-central1-a

gcloud compute instances delete evox-p3s-builder --zone=us-central1-a
```

## Local Build (default cnb)

Requires Linux, ~300+ GB free disk, and 64 GB RAM (or 32 GB RAM + 48 GB NVMe swapfile for Android 17 `soong_build`).

```bash
./scripts/sync.sh           # repo init Evolution-X cnb + sync EvolutionXS21UE/* trees (branch cnb)
./scripts/apply-patches.sh  # applies shared and stable-only patches, skipping changes already present
./scripts/build.sh all      # lunch lineage_p3s-cp2a-userdebug && m evolution + recovery + images
```

For `all`, `evolution`, `boot` and `recovery`, the build helper runs the kernel's `setlocalversion` once on the host. Kbuild reuses the resulting Git suffix through a temporary `.scmversion`, avoiding repeated scans of the kernel tree on slow disks. The helper preserves any existing `.scmversion` and removes its own on exit. Set `EVOX_CACHE_KERNEL_VERSION=0` to let Kbuild compute the suffix on every invocation.

*(To re-extract `vendor/samsung/p3s` fresh from Samsung FUS `G998BXXSJHZC2`, run `./scripts/fetch-and-extract-blobs.sh`.)*

## Repository Layout

| Path | Contents |
| --- | --- |
| `manifests/roomservice.xml`, `manifests/roomservice-cnb-q2.xml` | Branch-specific pins for Samsung, the SLSI HALs and PhhIms |
| `manifests/cnb-q2-pins.xml` | QPR2 local manifest locking upstream branch and review refs alongside the upstream release tags |
| `manifests/p3s-evox-cnb-pinned.xml` | Full `repo manifest -r` commit-pinned snapshot of the synced Evolution X `cnb` tree |
| `project-patches/` | Shared SIM patch, stable recovery model guards and Updater changes. Both kernel branches include the Broadcom SAE fix. |
| [`scripts/check_device.py`](scripts/check_device.py) | Read-only ADB report for the [December 24 follow-up checks](docs/HARDWARE_STATUS.md#december-24-follow-up) |
| `ota/` | Read-only Cloudflare Worker, R2 configuration and release notes |
| `scripts/` | Shared `branch-config.sh` and turnkey `gcp-setup.sh`, `gcp-full-build.sh`, `sync.sh`, `apply-patches.sh`, `fetch-and-extract-blobs.sh`, `extract-blobs.sh`, `build.sh`, `samfirm.py` |
| `tests/` | Offline profile and manifest tests. Run `python3 -m unittest discover -s tests -v` |
| `docs/` | `BRANCH_EVALUATION.md`, `BUILD_REPORT.md`, `HARDWARE_STATUS.md`, `INSTALL.md` |
| `artifacts-SHA256SUMS` | Verified SHA-256 checksums for the final build ZIP and matching partition images |

## Credits & Upstream Sources

- [Evolution-X/manifest](https://github.com/Evolution-X/manifest) (`cnb`, `cnb-q2`)
- [sino-Git379/android_device_samsung_p3s](https://github.com/sino-Git379/android_device_samsung_p3s) (original `p3s` device tree)
- [exy2100](https://github.com/exy2100) (`universal2100-common`, `vendor-common`, `o1s`, `hardware/samsung`, `slsi_sepolicy`, `exynos`)
- **Macktherealonereally** — upstream `exy2100` PRs: [`hardware_samsung` PR #1](https://github.com/exy2100/android_hardware_samsung/pull/1) (`3dfe3ef`), [PR #2](https://github.com/exy2100/android_hardware_samsung/pull/2) (`fd71d3b`), [PR #4](https://github.com/exy2100/android_hardware_samsung/pull/4) (`b3c78b1`), [PR #5](https://github.com/exy2100/android_hardware_samsung/pull/5) (`eedc6c5`, `c80f153`); [`universal2100-common` PR #2](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/2), [PR #3](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/3), [PR #4](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/4), [PR #5](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/5), [PR #7](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/7), [PR #9](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/9), [PR #10](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/10), [PR #11](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/11), [PR #12](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/12); [`o1s` PR #4](https://github.com/exy2100/android_device_samsung_o1s/pull/4), [PR #5](https://github.com/exy2100/android_device_samsung_o1s/pull/5), [PR #6](https://github.com/exy2100/android_device_samsung_o1s/pull/6)
- **mst8981** — Exynos EPIC AIDL implementation ([`exy2100/android_hardware_samsung_slsi-linaro_exynos@92e2a53`](https://github.com/exy2100/android_hardware_samsung_slsi-linaro_exynos/commit/92e2a5380c42e68f0bd9dfba613ef7c504b8afd1))
- **Atakan** — `system_app` `sysfs_fingerprint` SELinux fix ([`exy2100/android_device_samsung_slsi_sepolicy@776eaec`](https://github.com/exy2100/android_device_samsung_slsi_sepolicy/commit/776eaec37c8306245d3543704159ab8f2776f6ef))
- [jonte1809/lineage24-p3s](https://github.com/jonte1809/lineage24-p3s) (LineageOS 24.0 / Android 17 `p3s` forward-port fixes & `samfirm.py`)
- [FlopKernel-Series/flop_exynos2100_kernel](https://github.com/FlopKernel-Series/flop_exynos2100_kernel) (FloppyKernel `5.4.305` for Exynos 2100)
- [krazey/ims](https://github.com/krazey/ims) (`PhhIms` open-source VoLTE/VoWiFi IMS with WebRTC AEC3 & RNNoise, `cnb-q2`)
- [Macktherealonereally/galaxy-s21-exynos-lineageos-fixes](https://github.com/Macktherealonereally/galaxy-s21-exynos-lineageos-fixes) (S21 VoLTE, radio library wrapper and WPA3 hotspot work)
- LineageOS (`lineage-24.0` Samsung SLSI HALs & sepolicy)

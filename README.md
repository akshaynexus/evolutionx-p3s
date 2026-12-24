# Evolution X Android 17 (`cnb`) for Samsung Galaxy S21 Ultra Exynos (`p3s`)

Reproducible manifests, forward-ported Android 17 / Evolution X patches, curated configs, and turnkey GCP / local build scripts for building a native, device-specific **Evolution X 12.5 (Android 17 `cp2a`)** ROM for the **Samsung Galaxy S21 Ultra 5G Exynos** (`SM-G998B` / `SM-G998B/DS`, codename `p3s`, SoC Exynos 2100 / `universal2100`).

> **Repository boundary:** This repository contains **only** manifests, patches, open-source configs/HAL shims, scripts, and documentation. **No proprietary Samsung blobs, stock FUS firmware, ROM ZIPs, images, `out/` trees, or signing keys are ever committed.**

## Target Summary

| Property | Value |
| --- | --- |
| Device | Samsung Galaxy S21 Ultra 5G Exynos (`SM-G998B` / `SM-G998B/DS`) |
| Codename | `p3s` (Exynos 2100 / `universal2100`, ARM64) |
| ROM Base | Evolution X `cnb` (`android-17.0.0_r1` / LineageOS 24.0 / `cp2a`, EvoX 12.5) |
| Build Target | `lunch lineage_p3s-cp2a-userdebug` && `m evolution` |
| Kernel | **FloppyKernel `5.4.305`** (`FlopKernel-Series/flop_exynos2100_kernel`, Vanilla) + Android 17 VINTF level-7 configs, `CONFIG_CFI_CLANG`, narrow `__nocfi` initcall dispatch, `sched_feat_keys` export |
| IMS / Calling | Open-source **VoLTE & VoWiFi** (`krazey/ims` `PhhIms` + WebRTC AEC3 + RNNoise + `Iwlan` + `QualifiedNetworksService`) |
| Stock Firmware Base | Official Samsung FUS `G998BXXSJHZC2` (fetched via `scripts/samfirm.py`) |

See [`docs/BRANCH_EVALUATION.md`](docs/BRANCH_EVALUATION.md) for why `cnb` was selected over `cnb-q2`, [`docs/BUILD_REPORT.md`](docs/BUILD_REPORT.md) + [`artifacts-SHA256SUMS`](artifacts-SHA256SUMS) for the verified build report & checksums, [`docs/HARDWARE_STATUS.md`](docs/HARDWARE_STATUS.md) for subsystem & verification status, and [`docs/INSTALL.md`](docs/INSTALL.md) for step-by-step installation instructions.

## Standalone Device, Kernel, Hardware & Vendor Trees (`EvolutionXS21UE`)

All device, common, kernel, hardware, sepolicy, and vendor trees are maintained as proper standalone forks (branch `cnb`, preserving upstream commit history and authorship) under **[`github.com/EvolutionXS21UE`](https://github.com/EvolutionXS21UE)** with `evolution.dependencies` configured for `breakfast p3s`:

- **Device (`p3s`):** [`EvolutionXS21UE/device_samsung_p3s`](https://github.com/EvolutionXS21UE/device_samsung_p3s)
- **Common (`universal2100-common`):** [`EvolutionXS21UE/device_samsung_universal2100-common`](https://github.com/EvolutionXS21UE/device_samsung_universal2100-common)
- **Kernel (FloppyKernel `5.4.305`):** [`EvolutionXS21UE/kernel_samsung_universal2100`](https://github.com/EvolutionXS21UE/kernel_samsung_universal2100)
- **Hardware (`hardware/samsung`):** [`EvolutionXS21UE/hardware_samsung`](https://github.com/EvolutionXS21UE/hardware_samsung)
- **Exynos EPIC HAL:** [`EvolutionXS21UE/hardware_samsung_slsi-linaro_exynos`](https://github.com/EvolutionXS21UE/hardware_samsung_slsi-linaro_exynos)
- **SLSI Sepolicy:** [`EvolutionXS21UE/device_samsung_slsi_sepolicy`](https://github.com/EvolutionXS21UE/device_samsung_slsi_sepolicy)
- **Vendor (`p3s` — `G998BXXSJHZC2`):** [`EvolutionXS21UE/vendor_samsung_p3s`](https://github.com/EvolutionXS21UE/vendor_samsung_p3s)
- **Vendor (`universal2100-common`):** [`EvolutionXS21UE/vendor_samsung_universal2100-common`](https://github.com/EvolutionXS21UE/vendor_samsung_universal2100-common)

`manifests/roomservice.xml` and the build scripts in this repo sync and build directly from **`EvolutionXS21UE`** (`cnb`), with only 1 pending upstream Evolution X PR ([`frameworks_opt_telephony#3`](https://github.com/Evolution-X/frameworks_opt_telephony/pull/3)) applied via `scripts/apply-patches.sh` until merged upstream ([`frameworks_base#130`](https://github.com/Evolution-X/frameworks_base/pull/130) is already merged in `Evolution-X/frameworks_base@04287d16`).

## Prebuilt Release Downloads

- **Recommended (single unsplit 2.9 GiB ROM ZIP + Odin tar + images):** **[SourceForge (`evolutionx-p3s / v12.5-20261224-p3s`)](https://sourceforge.net/projects/evolutionx-p3s/files/v12.5-20261224-p3s/)**
- **Mirror (split ROM ZIP `.part00`/`.part01`):** **[GitHub Releases (`v12.5-20261224-p3s`)](https://github.com/akshaynexus/evolutionx-p3s/releases/tag/v12.5-20261224-p3s)**

See [`docs/INSTALL.md`](docs/INSTALL.md) for flashing instructions.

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

## Local Build (Step-by-Step)

Requires Linux, ~300+ GB free disk, and 64 GB RAM (or 32 GB RAM + 48 GB NVMe swapfile for Android 17 `soong_build`).

```bash
./scripts/sync.sh           # repo init Evolution-X cnb + sync EvolutionXS21UE/* trees (branch cnb)
./scripts/apply-patches.sh  # applies the 1 remaining pending upstream Evolution X PR (auto-skips once merged)
./scripts/build.sh all      # lunch lineage_p3s-cp2a-userdebug && m evolution + recovery + images
```
*(To re-extract `vendor/samsung/p3s` fresh from Samsung FUS `G998BXXSJHZC2`, run `./scripts/fetch-and-extract-blobs.sh`.)*

## Repository Layout

| Path | Contents |
| --- | --- |
| `manifests/roomservice.xml` | Pinned SHA local manifest for all Exynos 2100 / `p3s` / Samsung SLSI HAL repositories |
| `manifests/p3s-evox-cnb-pinned.xml` | Full `repo manifest -r` commit-pinned snapshot of the synced Evolution X `cnb` tree |
| `project-patches/` | Pending upstream Evolution X ROM PR patch (`frameworks_opt_telephony.patch` for [`frameworks_opt_telephony#3`](https://github.com/Evolution-X/frameworks_opt_telephony/pull/3)); [`frameworks_base#130`](https://github.com/Evolution-X/frameworks_base/pull/130) is already merged upstream, and all device/common/kernel/hardware/sepolicy/vendor changes live in [`EvolutionXS21UE`](https://github.com/EvolutionXS21UE) |
| `scripts/` | Turnkey `gcp-setup.sh`, `gcp-full-build.sh`, `sync.sh`, `apply-patches.sh`, `fetch-and-extract-blobs.sh`, `extract-blobs.sh`, `build.sh`, `samfirm.py` |
| `docs/` | `BRANCH_EVALUATION.md`, `BUILD_REPORT.md`, `HARDWARE_STATUS.md`, `INSTALL.md` |
| `artifacts-SHA256SUMS` | Verified SHA-256 checksums for the final build ZIP and matching partition images |

## Credits & Upstream Sources

- [Evolution-X/manifest](https://github.com/Evolution-X/manifest) (`cnb`)
- [sino-Git379/android_device_samsung_p3s](https://github.com/sino-Git379/android_device_samsung_p3s) (original `p3s` device tree)
- [exy2100](https://github.com/exy2100) (`universal2100-common`, `vendor-common`, `o1s`, `hardware/samsung`, `slsi_sepolicy`, `exynos`)
- **Macktherealonereally** — upstream `exy2100` PRs: [`hardware_samsung` PR #1](https://github.com/exy2100/android_hardware_samsung/pull/1) (`3dfe3ef`), [PR #2](https://github.com/exy2100/android_hardware_samsung/pull/2) (`fd71d3b`), [PR #4](https://github.com/exy2100/android_hardware_samsung/pull/4) (`b3c78b1`), [PR #5](https://github.com/exy2100/android_hardware_samsung/pull/5) (`eedc6c5`, `c80f153`); [`universal2100-common` PR #2](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/2), [PR #3](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/3), [PR #4](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/4), [PR #5](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/5), [PR #7](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/7), [PR #9](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/9), [PR #10](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/10), [PR #11](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/11), [PR #12](https://github.com/exy2100/android_device_samsung_universal2100-common/pull/12); [`o1s` PR #4](https://github.com/exy2100/android_device_samsung_o1s/pull/4), [PR #5](https://github.com/exy2100/android_device_samsung_o1s/pull/5), [PR #6](https://github.com/exy2100/android_device_samsung_o1s/pull/6)
- **mst8981** — Exynos EPIC AIDL implementation ([`exy2100/android_hardware_samsung_slsi-linaro_exynos@92e2a53`](https://github.com/exy2100/android_hardware_samsung_slsi-linaro_exynos/commit/92e2a5380c42e68f0bd9dfba613ef7c504b8afd1))
- **Atakan** — `system_app` `sysfs_fingerprint` SELinux fix ([`exy2100/android_device_samsung_slsi_sepolicy@776eaec`](https://github.com/exy2100/android_device_samsung_slsi_sepolicy/commit/776eaec37c8306245d3543704159ab8f2776f6ef))
- [jonte1809/lineage24-p3s](https://github.com/jonte1809/lineage24-p3s) (LineageOS 24.0 / Android 17 `p3s` forward-port fixes & `samfirm.py`)
- [FlopKernel-Series/flop_exynos2100_kernel](https://github.com/FlopKernel-Series/flop_exynos2100_kernel) (FloppyKernel `5.4.305` for Exynos 2100)
- [krazey/ims](https://github.com/krazey/ims) (`PhhIms` open-source VoLTE/VoWiFi IMS with WebRTC AEC3 & RNNoise)
- LineageOS (`lineage-24.0` Samsung SLSI HALs & sepolicy)

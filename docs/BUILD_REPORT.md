# Build & Verification Report — Evolution X 12.5 (Android 17 `cnb`) for `p3s`

- **Build date:** 2026-12-22 / 2026-12-23
- **Target:** `lunch lineage_p3s-cp2a-userdebug`
- **Build command:** `m evolution recoveryimage bootimage vendorbootimage dtboimage vbmetaimage` (full release dexpreopt enabled; `WITH_GMS=true`)
- **ROM version:** `EvolutionX-17.0-20261222-p3s-12.5-Unofficial` (`BUILD_ID=CP2A.260605.016`, `PLATFORM_SECURITY_PATCH=2026-12-01`)
- **Stock firmware blob base:** Official Samsung FUS `G998BXXSJHZC2/G998BOXMJHZC2/G998BXXSJHZA6/G998BXXSJHZC2` (`SM-G998B` / `DBT`)
- **Build host:** `rogstrixpc` (AMD Ryzen Threadripper 2950X 16c/32t, 62 GiB RAM + 62 GiB zram, Samsung 970 EVO Plus NVMe for `out/` + `ccache`, CachyOS Linux)
- **Physical-device status:** **NOT TESTED ON PHYSICAL HARDWARE** (build & packaging verification only).

## Build-Time Verification Gates

| Check | Result | Details |
| --- | --- | --- |
| **SELinux (`secilc`)** | **PASS** | `vendor_sepolicy.cil` compiled and validated cleanly against `plat_sepolicy.cil`, `system_ext_sepolicy.cil`, `product_sepolicy.cil`, `plat_pub_versioned.cil`, and `202604.cil` (enforcing policy; zero permissive overrides or broad allow rules). |
| **VINTF (`check_target_files_vintf.py`)** | **PASS (`COMPATIBLE`)** | `checkvintf --check-compat` returned `COMPATIBLE` across `/system`, `/system_ext`, `/product`, `/vendor`, `/odm`, `/apex`, and kernel configs (`ro.product.first_api_level=30`). |
| **OTA Packaging** | **PASS** | `Package Complete: out/target/product/p3s/EvolutionX-17.0-20261222-p3s-12.5-Unofficial.zip` (`3,055,649,509` bytes / 2.9 GiB, signed with `signapk.jar`). |
| **Archive Integrity (`unzip -t`)** | **PASS** | `No errors detected in compressed data of EvolutionX-17.0-20261222-p3s-12.5-Unofficial.zip`. |
| **Ninja / Siso completion** | **PASS** | `state 767677 entries`, `missingOutputs:0`, `missingDigests:0` for all 6 targets (`evolution`, `recoveryimage`, `bootimage`, `vendorbootimage`, `dtboimage`, `vbmetaimage`). |

## Packaged Component Checks

- **Stock ABOX audio firmware (exact SHA-256 match against `G998BXXSJHZC2` vendor dump):**
  - `vendor/firmware/APVD_AUDIO_SLSI.bin`: `c38f37fc1083a475d74a3d034b75e9c9cc5195a0dd2e2935ea8750325316eb1b`
  - `vendor/firmware/txse4.bin`: `68e449f625036c9d2ad9fbd45e7bd25c66d603de68811669716e0c02447208f7`
- **Audio / Sensor / Display configs (bit-for-bit `cmp` match against stock dump):**
  - `vendor/etc/mixer_paths.xml` (196,067 bytes) — MATCH
  - `vendor/etc/mixer_gains.xml` (130,391 bytes) — MATCH
  - `vendor/etc/sensors/hals.conf` (155 bytes) — MATCH
  - `vendor/etc/displayconfig/default.xml` (1,626 bytes) — present
- **CS40L25A haptic firmware (single copy each in `vendor/firmware/`, zero duplicates):**
  - `cs40l20.bin` (8,808 bytes), `cs40l25a.wmfw` (38,224 bytes), `cs40l25a_exc.bin` (48 bytes), `cs40l25a_f0.bin` (48 bytes)
- **Samsung Health HAL (`vendor.lineage.health` V2 AIDL):**
  - `vendor/bin/hw/vendor.lineage.health-service.samsung` (31,800 bytes)
  - `vendor/etc/vintf/manifest/vendor.lineage.health-service.samsung.xml`: `vendor.lineage.health` v2 (`IChargingControl/default`, `IFastCharge/default`)
- **Camera `rear4` / OIS `chown` permissions:** verified present in `vendor/etc/init/init.exynos2100.rc` (lines 579–660).
- **UDFPS & Evolution X / PDA properties:**
  - `ro.vendor.fingerprint.request_touch_event=true` (`vendor/build.prop`)
  - `ro.build.fingerprint=samsung/p3sxxx/essi:15/AP3A.240905.015.A2/G998BXXSJHZC2:user/release-keys`
  - `ro.build.PDA=G998BXXSJHZC2`
  - `ro.evolution.device=p3s`, `ro.evolution.version=17.0`, `ro.evolution.build.type=Unofficial`, `ro.evolution.build.version=EvolutionX-17.0-20261222-p3s-12.5-Unofficial`
- **Kernel modules:** `vendor_ramdisk/lib/modules/modules.load` (3,568 bytes) and `vendor_dlkm/lib/modules/modules.load` (39 bytes) staged.

## Issues Resolved During Compilation

1. **Duplicate `proc_dirty_bytes` / `proc_dirty_background_bytes` `genfscon` rules (`vendor_sepolicy.cil`):** `device/samsung/universal2100-common/sepolicy/vendor/genfs_contexts` collided with `device/lineage/sepolicy/common/private/genfs_contexts` (which already labels both nodes as `proc_dirty` and grants `vendor_init` write permission in `device/lineage/sepolicy/common/vendor/vendor_init.te`). Fixed cleanly in `project-patches/device_samsung_universal2100-common.patch` (commit `d8724f7`).
2. **Prebuilt `perl` missing `libcrypt.so.1` on rolling Linux distros (Arch/CachyOS):** LineageOS's `prebuilts/tools-lineage/linux-x86/bin/perl` (invoked during kernel `kheaders_data.tar.xz` / `oid_registry_data.c`) links against `libcrypt.so.1`. Added automatic single-library shim fallback in `scripts/build.sh` (commit `411bfee`) sourcing `libcrypt.so.1` from AOSP's own host sysroot when the host lacks `libcrypt.so.1`.
3. **Global `_JAVA_OPTIONS=-Xmx24g` RAM spikes & `ccache 4.x` compression flag:** Removed global `_JAVA_OPTIONS` override so Soong's per-tool JVM heap caps apply, and switched uncompressed Btrfs ccache mode to `CCACHE_NOCOMPRESS=true`.

## Artifact SHA-256 Checksums

Stored verbatim in [`../artifacts-SHA256SUMS`](../artifacts-SHA256SUMS):

| File | Size | SHA-256 |
| --- | --- | --- |
| `EvolutionX-17.0-20261222-p3s-12.5-Unofficial.zip` | 2.9 GiB (`3,055,649,509` B) | `3afcea221740b1499ba1af1c2d1553903953196975c5df74f604add8fc2c6714` |
| `recovery.img` | 64 MiB | `cbf89b58c3dc20b7647f33f4f5c4a971cbacaa1374c926e4f8d55164696deee7` |
| `boot.img` | 64 MiB | `08761a77b26672bfc763fcab68756a354efdccb9acd73c7234d2ef3a1f920d17` |
| `vendor_boot.img` | 64 MiB | `439a9e70d4de165b1fdd02d1650a5aa91b01928d8be8f6de21e23f35b4cd6a96` |
| `dtbo.img` | 8.0 MiB | `3f3ea86313fe0f7336d0eb05ed01fb8c44ef545fadebc4b071451f29c4c6d114` |
| `vbmeta.img` | 64 KiB | `4e74d13d7732e6cd3ea8414864c93f3018bdcda868fd2265bcd2fc89b436dae7` |

## ccache Summary (Cold Build)

- **Cacheable calls:** `114,118 / 130,374` (`87.53%`)
- **Hits:** `27,593` (`24.18%` — `12,095` direct, `15,498` preprocessed)
- **Cache size on disk:** `31.2 GB / 100.0 GB`

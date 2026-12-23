# Build & Verification Report — Evolution X 12.5 (Android 17 `cnb`) for `p3s`

- **Build date:** 2026-12-23 (`v2` release build)
- **Target:** `lunch lineage_p3s-cp2a-userdebug`
- **Build command:** `m evolution recoveryimage bootimage vendorbootimage dtboimage vbmetaimage` (full release dexpreopt enabled; `WITH_GMS=true`)
- **ROM version:** `EvolutionX-17.0-20261223-p3s-12.5-Unofficial` (`BUILD_ID=CP2A.260605.016`, `PLATFORM_SECURITY_PATCH=2026-12-01`)
- **Kernel:** **FloppyKernel `5.4.305`** (`FlopKernel-Series/flop_exynos2100_kernel` @ `dc17ad08a8b4f7fcabd3f949d9c83ff11c5f80ee`, `exynos2100-unified_defconfig`, Vanilla) + Android 17 VINTF level-7 kernel configs, `CONFIG_CFI_CLANG=y`, narrow `__nocfi` initcall dispatch, and `EXPORT_SYMBOL_GPL(sched_feat_keys)`
- **Stock firmware blob base:** Official Samsung FUS `G998BXXSJHZC2/G998BOXMJHZC2/G998BXXSJHZA6/G998BXXSJHZC2` (`SM-G998B`, bit `J`)
- **Build host:** `rogstrixpc` (AMD Ryzen Threadripper 2950X 16c/32t, 62 GiB RAM + 62 GiB zram, Samsung 970 EVO Plus NVMe for `out/` + `ccache`, CachyOS Linux)
- **Physical-device status:** **NOT TESTED ON PHYSICAL HARDWARE** (build & packaging verification only).

## What's New in `v12.5-20261223-p3s`

1. **Open-source VoLTE & VoWiFi (`krazey/ims` @ `a3fec01ebc4f51c39026565c4a451fef454637fa`):**
   - Built & packaged `PhhIms.apk` (with native `librnnoise_jni.so` and `libwebrtc_aec_jni.so` + built-in `SipAudioRecordRouting.pinBuiltinMic` keeping stock `mixer_paths.xml` untouched), `PhhImsOverlay.apk`, `privapp-permissions-me.phh.ims.xml`, `Iwlan.apk`, `QualifiedNetworksService.apk`, VoLTE/VoWiFi/IWLAN/QNS overlays, `persist.dbg.{volte,wfc}_avail_ovr=1` + `persist.dbg.allow_ims_off=1`, and `vendor_ims_prop` SELinux rules.
2. **FloppyKernel `5.4.305` (replacing stock `exy2100` `5.4.302`):**
   - Replaces the `exy2100` 5.4.302 kernel (known to bootloop / drop Wi-Fi on physical `p3s` hardware) with FloppyKernel `5.4.305` Vanilla, dependency-ordered `modules.load` (283 vendor_ramdisk / 281 recovery / `input_booster_lkm` vendor_dlkm), real `ikconfig` (`$(KCONFIG_CONFIG)`), and 100% Android 17 VINTF level-7 kernel config satisfaction.
3. **SSP SensorHub boot-race fix:**
   - Wired `/system/vendor/lib64/sensors.sensorhub_wait_for_mcu.so` into line 1 of `vendor/etc/sensors/hals.conf` and granted `r_dir_file(hal_sensors_default, sysfs_sensors)`.
4. **Enforcing SELinux domain for `vendor.samsung.hardware.sysinput-service` (`sec-sysinput-aidl`):**
   - Added `hal_sysinput_default` + `hal_sysinput_default_exec` + `hal_sysinput_service` (`ISehSysInputDev/default`) with least-privilege rules (`r_file_perms` on read-only `sysfs_sec_key`, binder with `hal_fingerprint_default` and `system_server`) passing `sepolicy_neverallows`.

## Build-Time Verification Gates

| Check | Result | Details |
| --- | --- | --- |
| **SELinux (`secilc` & `sepolicy_neverallows`)** | **PASS** | `vendor_sepolicy.cil` and all neverallow assertions passed cleanly (enforcing policy; zero permissive overrides or broad allow rules), including new `hal_sysinput_default`, `vendor_ims_prop`, and `hal_sensors_default` rules. |
| **VINTF (`check_target_files_vintf.py`)** | **PASS (`COMPATIBLE`)** | `checkvintf --check-compat` returned `COMPATIBLE` across `/system`, `/system_ext`, `/product`, `/vendor`, `/odm`, `/apex`, and FloppyKernel `5.4.305` `ikconfig` (`ro.product.first_api_level=30`, FCM level 7). |
| **OTA Packaging** | **PASS** | `Package Complete: out/target/product/p3s/EvolutionX-17.0-20261223-p3s-12.5-Unofficial.zip` (`3,070,504,196` bytes / 2.9 GiB, signed with `signapk.jar`). |
| **Archive Integrity (`unzip -t`)** | **PASS** | `No errors detected in compressed data of EvolutionX-17.0-20261223-p3s-12.5-Unofficial.zip`. |
| **Split/Rejoin Bit-for-Bit Check** | **PASS** | Rejoining `.part00` + `.part01` reproduced the exact SHA-256 `4a65fe0bddaf28c1dd1be4c2b6a04befe60be9eafe56bbcfe547ba211f11e273`. |

## Packaged Component Checks

- **VoLTE / VoWiFi IMS stack:**
  - `system/priv-app/PhhIms/PhhIms.apk` (3.0 MiB; embeds `lib/arm64-v8a/librnnoise_jni.so` + `lib/arm64-v8a/libwebrtc_aec_jni.so`)
  - `product/overlay/PhhImsOverlay.apk`, `system/etc/permissions/privapp-permissions-me.phh.ims.xml`
  - `system_ext/priv-app/Iwlan/Iwlan.apk`, `system_ext/priv-app/QualifiedNetworksService/QualifiedNetworksService.apk`
  - `product/etc/build.prop`: `persist.dbg.volte_avail_ovr=1`, `persist.dbg.wfc_avail_ovr=1`, `persist.dbg.allow_ims_off=1`
  - `vendor/etc/selinux/vendor_property_contexts`: `vendor.ril.ims.` → `u:object_r:vendor_ims_prop:s0`
- **FloppyKernel `5.4.305` & kernel modules:**
  - `extract-ikconfig out/target/product/p3s/kernel`: `Linux/arm64 5.4.305`, `CONFIG_AS_IS_LLVM=y`, `CONFIG_CFI_CLANG=y`, `CONFIG_VMAP_STACK=y`, `CONFIG_XFRM_MIGRATE=y`, `CONFIG_NET_SCH_TBF=y`, `CONFIG_CRYPTO_CHACHA20POLY1305=y`, `CONFIG_CRYPTO_XCBC=y`, `CONFIG_KFENCE=y`, `CONFIG_SCHED_DEBUG=y`, `# CONFIG_MODULE_FORCE_UNLOAD is not set`
  - `vendor_ramdisk/lib/modules/modules.load`: **283/283** `.ko` modules verified present (`ems`, `mcd-panel-s6e3had`, `snd-soc-samsung-abox`, `mali_kbase`, `mali_kbase_r38p0`, `dhd_bcm4389`, `fp_qbt2000`, `broadcom-sensorhub`, etc.)
  - `recovery/root/lib/modules/modules.load`: 281 modules; `vendor_dlkm/lib/modules/modules.load`: `input_booster_lkm`
- **SSP SensorHub wait shim:**
  - `vendor/etc/sensors/hals.conf` line 1: `/system/vendor/lib64/sensors.sensorhub_wait_for_mcu.so`
  - `vendor/lib64/sensors.sensorhub_wait_for_mcu.so` (15 KiB) packaged
- **`sec-sysinput-aidl` Enforcing SELinux:**
  - `vendor/etc/selinux/vendor_file_contexts`: `vendor.samsung.hardware.sysinput-service` → `hal_sysinput_default_exec`
  - `vendor/etc/selinux/vendor_service_contexts`: `vendor.samsung.hardware.sysinput.ISehSysInputDev/default` → `hal_sysinput_service`
  - `vendor/etc/vintf/manifest/vendor.samsung.hardware.sysinput-default.xml`: `ISehSysInputDev`
- **Stock ABOX audio firmware & configs (exact SHA-256 match against `G998BXXSJHZC2`):**
  - `vendor/firmware/APVD_AUDIO_SLSI.bin`: `c38f37fc1083a475d74a3d034b75e9c9cc5195a0dd2e2935ea8750325316eb1b`
  - `vendor/firmware/txse4.bin`: `68e449f625036c9d2ad9fbd45e7bd25c66d603de68811669716e0c02447208f7`
  - `vendor/etc/mixer_paths.xml`: `d412f8bc2ca9e7f3c3cced7544fa49b9f9c4456ae4c11bdcc6f8d11738e08931`
  - `vendor/etc/mixer_gains.xml`: `e930c9e19b248cc246f7734406e715a024d5fdfce675206a818c210ea20a0858`
- **CS40L25A haptic firmware (4 files, zero duplicates):** `cs40l20.bin`, `cs40l25a.wmfw`, `cs40l25a_exc.bin`, `cs40l25a_f0.bin`
- **Samsung Health HAL (`vendor.lineage.health` V2 AIDL):** `vendor/etc/vintf/manifest/vendor.lineage.health-service.samsung.xml` (`IChargingControl/default`, `IFastCharge/default`)
- **Camera `rear4`/OIS `chown` permissions** & **UDFPS `ro.vendor.fingerprint.request_touch_event=true`:** verified present.

## Artifact SHA-256 Checksums

Stored verbatim in [`../artifacts-SHA256SUMS`](../artifacts-SHA256SUMS):

| File | Size | SHA-256 |
| --- | --- | --- |
| `EvolutionX-17.0-20261223-p3s-12.5-Unofficial.zip` | 2.9 GiB (`3,070,504,196` B) | `4a65fe0bddaf28c1dd1be4c2b6a04befe60be9eafe56bbcfe547ba211f11e273` |
| `recovery.img` | 64 MiB | `dc28560d8b6e58fbffda9fedb2c417a6619b5eb07d975b726e1df1f1b3399914` |
| `boot.img` | 64 MiB | `9fbda94ffd67e333f8d004e6d42e5815ab85c0799ce6d49f1e6a6cccbccb682e` |
| `vendor_boot.img` | 64 MiB | `79665a9aa7922a17ca7b068eaf164df51bded5d4e66fc3e3294925039c4d3028` |
| `dtbo.img` | 8.0 MiB | `4e1763a56f5210e950243d348018ed1962fa3f4551f1de9718b94fdb2ba91a26` |
| `vbmeta.img` | 64 KiB | `668280bbe42f1239e3c33634f73be9d37ba94c969ad90afbe9aa4d1cbc9a6666` |
| `p3s.json` | 757 B | `495ae7592ba5d5db27c82fa15775154f22f99047005e0e536a68ae1497d54932` |

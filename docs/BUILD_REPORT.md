# Build & Verification Report — Evolution X 12.5 (Android 17 `cnb`) for `p3s`

- **Build date:** 2026-12-24 (`v3` release build — `v12.5-20261224-p3s`)
- **Target:** `lunch lineage_p3s-cp2a-userdebug`
- **Build command:** `m evolution recoveryimage bootimage vendorbootimage dtboimage vbmetaimage` (full release dexpreopt enabled; `WITH_GMS=true`)
- **ROM version:** `EvolutionX-17.0-20261224-p3s-12.5-Unofficial` (`BUILD_ID=CP2A.260605.016`, `PLATFORM_SECURITY_PATCH=2026-12-01`)
- **Kernel:** **FloppyKernel `5.4.305`** (`FlopKernel-Series/flop_exynos2100_kernel` @ `dc17ad08a8b4f7fcabd3f949d9c83ff11c5f80ee`, `exynos2100-unified_defconfig`, Vanilla) + Android 17 VINTF level-7 kernel configs, `CONFIG_CFI_CLANG=y` + `CONFIG_CFI_PERMISSIVE=y`, `CONFIG_DEFAULT_SUPPORT_AOSP=y`, narrow `__nocfi` initcall dispatch, `EXPORT_SYMBOL_GPL(sched_feat_keys)`, and Samsung S-Boot little-endian DTBO/DTB `custom0`/`custom1` headers
- **Stock firmware blob base:** Official Samsung FUS `G998BXXSJHZC2/G998BOXMJHZC2/G998BXXSJHZA6/G998BXXSJHZC2` (`SM-G998B`, bit `J`)
- **Build host:** `rogstrixpc` (AMD Ryzen Threadripper 2950X 16c/32t, 62 GiB RAM + 62 GiB zram, Samsung 970 EVO Plus NVMe for `out/` + `ccache`, CachyOS Linux)
- **Physical-device status:** **Full Evolution X 12.5 Android 17 OS verified booting cleanly under Enforcing SELinux on physical `SM-G998B` (HW rev 22, `G998BXXSJHZC2`)** — WQHD+ 120 Hz display, Mali-G78 Vulkan RenderEngine, Codec2 AIDL, Health/Thermal/Charging Control, SSP SensorHub, 5 camera devices, 5 GHz Wi-Fi, BT, NFC, Haptics, VoLTE/IMS stack, and speaker audio fixes verified live on hardware. New fixes baked into `v12.5-20261224-p3s` (Gboard NPE, SoundBoosterPlus session-0 / notification crackle, Dolby toggle, Codec2 SBWC disable, QBT2608 fingerprint + SysInput `system_app` policy, disabled SIM visibility) are build-verified and awaiting dirty-flash soak test.

## What's New in `v12.5-20261224-p3s`

1. **Audio playback crackling fixed (hardware-verified on `SM-G998B`):**
   - Removed unsupported `<mixPort name="haptic">` (`AUDIO_CHANNEL_OUT_STEREO_HAPTIC_A`) and `,haptic` routes from `audio_policy_configuration.xml` (matches stock `G998BXXSJHZC2`, eliminating 3-channel PCM mismatches on Samsung's 2-channel `audio.primary.exynos2100.so` stream).
2. **AKG dual-speaker tuning (`SoundBoosterPlus`) + notification crackle fix + Dolby Atmos toggle fix:**
   - Patched `SB_init` (`state = 2` → `1`) in 32/64-bit `libsamsungSoundbooster_plus.so` via `extract-files.py` `.sig_replace` so AOSP `EFFECT_CMD_ENABLE` activates Samsung's stock `/vendor/etc/SoundBoosterParam.txt` speaker EQ (auto-bypassed on BT/USB/headphones/earpiece via `SoundBooster::isEnabledDevice`).
   - Moved `SoundBoosterPlus` off per-session `<postprocess>` (restoring stock `G998B` `audio_effects.xml`) onto **global output-mix session `0`** in persistent `SamsungDAP` (`DolbyCore.kt`), guaranteeing in-place `PCM_FLOAT` processing (`inBuf == outBuf`) and avoiding `SB_process`'s int16-only `ACCUMULATE` loop that crackled on notifications.
   - Fixed `DolbyCore.setEnabled(true)` to call `setProfile(getProfile())` (`EFFECT_PARAM_EFF_ENAB = 1`) immediately on toggle.
3. **QBT2608 ultrasonic fingerprint enrollment + Enforcing SysInput SELinux fix:**
   - Removed `ro.vendor.fingerprint.request_touch_event=true` from `device/samsung/p3s/vendor.prop` (matching upstream `o1s`/`p3s`; Qualcomm QBT2608 uses hardware `WUHB` interrupts, and `SEM_REQUEST_TOUCH_EVENT` aborted `QFPControl_DeviceWaitInt` → Trustlet error `48`).
   - Added `system_app` (`SamsungBiometrics`) binder access, `/dev/tspio` (`tspio_device`), `input_device`, and `sysfs_sec_touchscreen` to `hal_sysinput_default.te`, plus `hal_power_default` → `hal_thermal`.
4. **Video playback GPU composition fix (`exy2100#12`):**
   - Set `vendor.debug.c2.sbwc.enable=false` in `device/samsung/universal2100-common/vendor.prop` so Exynos Codec2 decoders (e.g. `c2.exynos.vp9.decoder`) output uncompressed NV12 instead of SBWC (`pixel-format=304`) that Mali GPU / Chrome overlays cannot sample.
5. **Physical SIM disable/re-enable fix:**
   - Updated `SubscriptionManagerService.getIccIdsOfInsertedPhysicalSims()` (`project-patches/frameworks_opt_telephony.patch`) so disabled physical SIMs whose ATR reports eUICC support remain visible and re-enableable in **Settings → SIMs** when `EuiccManager` is disabled or has no EID.
6. **Gboard dialog crash fix + stock `prebuilts/misc`:**
   - Guarded null `WindowManager` in `AxDialogBlurController.java` (`project-patches/frameworks_base.patch`) fixing Gboard floating-dialog NPE.
   - Dropped obsolete `project-patches/prebuilts_misc.patch`; builds cleanly against 100% stock `prebuilts/misc`.

## Build-Time Verification Gates

| Check | Result | Details |
| --- | --- | --- |
| **SELinux (`secilc` & `sepolicy_neverallows`)** | **PASS** | `vendor_sepolicy.cil` and all neverallow assertions passed cleanly (enforcing policy; zero permissive overrides), including `hal_sysinput_default` + `system_app` + `tspio_device`, `hal_power_default` → `hal_thermal`, `hal_health_default` → `hal_thermal`, `vendor_ims_prop`, and `hal_sensors_default`. |
| **VINTF (`check_target_files_vintf.py`)** | **PASS (`COMPATIBLE`)** | `checkvintf --check-compat` returned `COMPATIBLE` across `/system`, `/system_ext`, `/product`, `/vendor`, `/odm`, `/apex`, and FloppyKernel `5.4.305` `ikconfig` (`ro.product.first_api_level=30`, FCM level 7). |
| **OTA Packaging** | **PASS** | `Package Complete: out/target/product/p3s/EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip` (`3,071,922,776` bytes / 2.9 GiB, signed with `signapk.jar`). |
| **Archive Integrity (`unzip -tq`)** | **PASS** | `No errors detected in compressed data of EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip`. |
| **Split/Rejoin Bit-for-Bit Check** | **PASS** | Rejoining `.part00` + `.part01` reproduced the exact SHA-256 `1128f170cbb4a5889bc429b7ff7298a1527dd12395324d9f3ad5a50da9e23d13`. |

## Packaged Component Checks

- **Codec2 & Video (`vendor/build.prop`):** `media.c2.hal.selection=aidl`, `vendor.debug.c2.sbwc.enable=false`
- **Fingerprint (`vendor/build.prop`):** `ro.vendor.fingerprint.type=udfps`, `ro.vendor.fingerprint.force_calibrate=true`, `ro.vendor.fingerprint.sensor_location=720|2420|150` (`request_touch_event` removed)
- **Audio & Effects:**
  - `vendor/etc/audio_policy_configuration.xml`: stock-aligned (no `haptic` mixPort)
  - `vendor/etc/audio_effects.xml`: stock `<postprocess>` (`sa3d` on `music`/`ring`/`alarm`); `SoundBoosterPlus` + `DAX3` attached on global session `0` via persistent `SamsungDAP` (`DolbyCore.kt`)
  - Stock ABOX firmware & mixer configs (`APVD_AUDIO_SLSI.bin`, `txse4.bin`, `mixer_paths.xml`, `mixer_gains.xml`) exact SHA-256 match against `G998BXXSJHZC2`
- **VoLTE / VoWiFi IMS stack:** `PhhIms.apk` (with `librnnoise_jni.so` + `libwebrtc_aec_jni.so`), `PhhImsOverlay.apk`, `Iwlan.apk`, `QualifiedNetworksService.apk`, `persist.dbg.{volte,wfc}_avail_ovr=1`
- **FloppyKernel `5.4.305`:** 283/283 `vendor_ramdisk` modules, 281 `recovery` modules, `input_booster_lkm` in `vendor_dlkm`, Android 17 VINTF level-7 `ikconfig`
- **SSP SensorHub wait shim:** `sensors.sensorhub_wait_for_mcu.so` on line 1 of `vendor/etc/sensors/hals.conf`
- **Samsung Health HAL (`vendor.lineage.health` V2 AIDL):** `IChargingControl/default` + `IFastCharge/default`

## Artifact SHA-256 Checksums

Stored verbatim in [`../artifacts-SHA256SUMS`](../artifacts-SHA256SUMS):

| File | Size | SHA-256 |
| --- | --- | --- |
| `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip` | 2.9 GiB (`3,071,922,776` B) | `1128f170cbb4a5889bc429b7ff7298a1527dd12395324d9f3ad5a50da9e23d13` |
| `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part00` | 1.5 GiB | `8a71bbfea9d5074707161eca4751f38828e82e43bbebeab72fbdb065fcf41996` |
| `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part01` | 1.4 GiB | `d419e9cfe0acaf99562d52e91ecc6af5378b98f39470a2716dc4660fbc596453` |
| `recovery-vbmeta-odin.tar` | 65 MiB | `b7e50d6c8639b572559f28447d8d3b0b65032a0f66f452f2be03f00a9dd82e86` |
| `recovery.img` | 64 MiB | `bc94b2ceff9d9f7436f18988cde39e0b680b3ce8b944acd21fd6338c8c9a57ca` |
| `vbmeta.img` | 64 KiB | `f9930076d20ecaf84a8fec19ef0514d60d45ddfcfa8f00e0b1563e56fe77291f` |
| `boot.img` | 64 MiB | `ac9fcf262ed9c8fff93f011997a7e695e5768f98897bf0da7f6df5840c7bd915` |
| `vendor_boot.img` | 64 MiB | `dc79a80657455045d418b52469e288d08e28158947c26fb734e29b7ca9a55469` |
| `dtbo.img` | 8.0 MiB | `3f94fc53fac85a6dcacf7b5519f172f7ed2bcd61fe0f02ecedfad1a03a3f5a5e` |
| `p3s.json` | 757 B | `6c1b9651d51a1aca50465fb2df173b126dcf5f72a5fe83f5e6f25840fb153196` |

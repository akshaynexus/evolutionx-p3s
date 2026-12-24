# Build & Verification Report — Evolution X 12.5 (Android 17 `cnb`) for `p3s`

- **Build date:** 2026-12-24 (`v3-r2` release build — `v12.5-20261224-p3s`)
- **Target:** `lunch lineage_p3s-cp2a-userdebug`
- **Build command:** `m evolution recoveryimage bootimage vendorbootimage dtboimage vbmetaimage` (full release dexpreopt enabled; `WITH_GMS=true`)
- **ROM version:** `EvolutionX-17.0-20261224-p3s-12.5-Unofficial` (`BUILD_ID=CP2A.260605.016`, `PLATFORM_SECURITY_PATCH=2026-12-01`)
- **Kernel:** **FloppyKernel `5.4.305`** (`FlopKernel-Series/flop_exynos2100_kernel` @ `dc17ad08a8b4f7fcabd3f949d9c83ff11c5f80ee`, `exynos2100-unified_defconfig`, Vanilla) + Android 17 VINTF level-7 kernel configs, `CONFIG_CFI_CLANG=y` + `CONFIG_CFI_PERMISSIVE=y`, `CONFIG_DEFAULT_SUPPORT_AOSP=y`, narrow `__nocfi` initcall dispatch, `EXPORT_SYMBOL_GPL(sched_feat_keys)`, and Samsung S-Boot little-endian DTBO/DTB `custom0`/`custom1` headers
- **Stock firmware blob base:** Official Samsung FUS `G998BXXSJHZC2/G998BOXMJHZC2/G998BXXSJHZA6/G998BXXSJHZC2` (`SM-G998B`, bit `J`)
- **Build host:** `rogstrixpc` (AMD Ryzen Threadripper 2950X 16c/32t, 62 GiB RAM + 62 GiB zram, Samsung 970 EVO Plus NVMe for `out/` + `ccache`, CachyOS Linux)
- **Physical-device status:** **Full Evolution X 12.5 Android 17 OS verified booting cleanly under Enforcing SELinux on physical `SM-G998B` (HW rev 22, `G998BXXSJHZC2`)** — WQHD+ 120 Hz display, Mali-G78 Vulkan RenderEngine, Codec2 AIDL, Health/Thermal/Charging Control, SSP SensorHub, **all 6 camera devices including 3× (`50`) & 10× periscope (`52`) telephoto**, 5 GHz Wi-Fi, BT, NFC, Haptics, **QBT2608 ultrasonic fingerprint (enrollment, lockscreen unlock, AoD FoD, cold-reboot template persistence, and Direct Boot post-reboot unlock)**, disabled physical SIM visibility, VoLTE/IMS stack, and speaker audio crackle fixes verified live on hardware.

## What's New in `v12.5-20261224-p3s`

1. **Audio playback crackling fixed (hardware-verified on `SM-G998B`):**
   - Removed unsupported `<mixPort name="haptic">` (`AUDIO_CHANNEL_OUT_STEREO_HAPTIC_A`) and `,haptic` routes from `audio_policy_configuration.xml` (matches stock `G998BXXSJHZC2`, eliminating 3-channel PCM mismatches on Samsung's 2-channel `audio.primary.exynos2100.so` stream).
2. **AKG dual-speaker tuning (`SoundBoosterPlus`) + notification crackle fix + Dolby Atmos toggle fix:**
   - Patched `SB_init` (`state = 2` → `1`) in 32/64-bit `libsamsungSoundbooster_plus.so` via `extract-files.py` `.sig_replace` so AOSP `EFFECT_CMD_ENABLE` activates Samsung's stock `/vendor/etc/SoundBoosterParam.txt` speaker EQ (auto-bypassed on BT/USB/headphones/earpiece via `SoundBooster::isEnabledDevice`).
   - Moved `SoundBoosterPlus` off per-session `<postprocess>` (restoring stock `G998B` `audio_effects.xml`) onto **global output-mix session `0`** in persistent `SamsungDAP` (`DolbyCore.kt`), guaranteeing in-place `PCM_FLOAT` processing (`inBuf == outBuf`) and avoiding `SB_process`'s int16-only `ACCUMULATE` loop that crackled on notifications.
   - Fixed `DolbyCore.setEnabled(true)` to call `setProfile(getProfile())` (`EFFECT_PARAM_EFF_ENAB = 1`) immediately on toggle.
3. **QBT2608 ultrasonic fingerprint fixed end-to-end under Enforcing SELinux (hardware-verified on `SM-G998B`):**
   - Granted `system_app` (`org.lineageos.biometrics`) read access to `sysfs_fingerprint` (`/sys/class/fingerprint/fingerprint/position`, `exy2100/slsi_sepolicy@776eaec`) so `BiometricService` programs the exact `p3s_r22` FoD rect (`570,2282,870,2582`) to `slsi_ts`, plus `sec_efs_file` create/write for `hal_fingerprint_default` (CBGE calibration writes) and `Session.cpp` CBGE enrollment retry (`exy2100/hw_samsung#5`).
   - Made `SamsungBiometrics` Direct Boot aware (`LOCKED_BOOT_COMPLETED`) and updated `BiometricService.computeDesiredState()` to check `isKeyguardLocked()` + `config_screen_off_udfps_default_on` (`exy2100/hw_samsung#2`), fixing post-reboot first-lockscreen FoD activation.
   - Removed `ro.vendor.fingerprint.request_touch_event=true` from `device/samsung/p3s/vendor.prop` and added `system_app` binder access, `/dev/tspio` (`tspio_device`), `input_device`, and `sysfs_sec_touchscreen` to `hal_sysinput_default.te`, plus `hal_power_default` → `hal_thermal`.
4. **10× periscope telephoto lens (`52`) exposed + 1080p60 camera video (`exy2100/hw_samsung#4`, `exy2100#7`, hardware-verified):**
   - Fixed GNU Make unescaped-comma bug in `device/samsung/p3s/device.mk` (`P3S_CAMERA_EXTRA_IDS := 50,52`) that had silently dropped camera ID `52` (`30.6 mm`, `f/4.9` 10× periscope telephoto). All 6 cameras (`0`, `1`, `2`, `3`, `50`, `52`) are now live in `dumpsys media.camera`.
   - Added `SamsungHighFpsVideo` (`high_fps_video=true`) and Aperture 1080p60 overlay across all lenses.
5. **12 upstream `exy2100` platform fixes integrated:**
   - NFC eSE `/dev/p3`/`/dev/p61`/`/dev/st54spi` `secure_element` ownership & `/data/nfc` label (`exy2100#2`, fixes SN100U `ABNORMAL_POWER(DPD)` wakeups every 11 s).
   - Wi-Fi regdomain fix (`config_wifiDriverSupportedNl80211RegChangedEvent=false`, `exy2100#3`), AoD wake brightness (`exy2100#11`) + AOSP fast display ramp (`exy2100/o1s#6`), `non_removable_euicc_slots=1` (`exy2100#9`), recovery USB 0.5 s settle (`exy2100#10`), built-in mic `audio_board_info.xml` (`exy2100/o1s#4`), `ChargingControl` newline trim (`exy2100/hw_samsung#1`), and boot AVC cleanup (`exy2100#4`/`#5`).
6. **Video playback GPU composition fix (`exy2100#12`):**
   - Set `vendor.debug.c2.sbwc.enable=false` in `device/samsung/universal2100-common/vendor.prop` so Exynos Codec2 decoders (e.g. `c2.exynos.vp9.decoder`) output uncompressed NV12 instead of SBWC (`pixel-format=304`) that Mali GPU / Chrome overlays cannot sample.
7. **Physical SIM disable/re-enable fix (hardware-verified):**
   - Updated `SubscriptionManagerService.getIccIdsOfInsertedPhysicalSims()` (`project-patches/frameworks_opt_telephony.patch`) so disabled physical SIMs whose ATR reports eUICC support remain visible and re-enableable in **Settings → SIMs** when `EuiccManager` is disabled or has no EID.
8. **Gboard dialog crash fix & stock `prebuilts/misc`:**
   - Guarded null `WindowManager` in `AxDialogBlurController.java` (`project-patches/frameworks_base.patch`) fixing Gboard floating-dialog NPE.
   - Dropped obsolete `project-patches/prebuilts_misc.patch`; builds cleanly against 100% stock `prebuilts/misc`.

## Build-Time Verification Gates

| Check | Result | Details |
| --- | --- | --- |
| **SELinux (`secilc` & `sepolicy_neverallows`)** | **PASS** | `vendor_sepolicy.cil` and all neverallow assertions passed cleanly (enforcing policy; zero permissive overrides), including `hal_sysinput_default` + `system_app` + `tspio_device`, `hal_power_default` → `hal_thermal`, `hal_health_default` → `hal_thermal`, `vendor_ims_prop`, and `hal_sensors_default`. |
| **VINTF (`check_target_files_vintf.py`)** | **PASS (`COMPATIBLE`)** | `checkvintf --check-compat` returned `COMPATIBLE` across `/system`, `/system_ext`, `/product`, `/vendor`, `/odm`, `/apex`, and FloppyKernel `5.4.305` `ikconfig` (`ro.product.first_api_level=30`, FCM level 7). |
| **OTA Packaging** | **PASS** | `Package Complete: out/target/product/p3s/EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip` (`3,071,942,849` bytes / 2.9 GiB, signed with `signapk.jar`). |
| **Archive Integrity (`unzip -tq`)** | **PASS** | `No errors detected in compressed data of EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip`. |
| **Split/Rejoin Bit-for-Bit Check** | **PASS** | Rejoining `.part00` + `.part01` reproduced the exact SHA-256 `90118997140790b2e6378819c0fb828f0a4bd66fbd8cc73653477c929235c915`. |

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
| `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip` | 2.9 GiB (`3,071,942,849` B) | `90118997140790b2e6378819c0fb828f0a4bd66fbd8cc73653477c929235c915` |
| `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part00` | 1.46 GiB | `8a7f640b94881f9a805d72904edef32305116ae2722424230f0080870a2e0fe7` |
| `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part01` | 1.40 GiB | `41a36cf0e8631e550f63cdd11d6202e6c00449ed2dd3c772b6141e50bac1dc3f` |
| `recovery-vbmeta-odin.tar` | 64.1 MiB | `2363d7519e5797efd219a5053a9d6c0c1603a4fd077c30c830351bfe1bf41bb6` |
| `recovery.img` | 64 MiB | `4fd2f0b435152a1a2e620471eaa03aa2135ebdf40ef50de7ad4e40c63e9aceb8` |
| `vbmeta.img` | 64 KiB | `76fcfde4ef22ce8292d0532a30a8b2b77ddf02b478522825743189da1b8869fb` |
| `boot.img` | 64 MiB | `ac9fcf262ed9c8fff93f011997a7e695e5768f98897bf0da7f6df5840c7bd915` |
| `vendor_boot.img` | 64 MiB | `c0b088129c7e048c156a57e3821104b3d11ffc0ddad94a975a11865afb32739b` |
| `dtbo.img` | 8.0 MiB | `69f99c8a932569e08fe4170987c44933b6203657f2b515bcafeb406b1cf2ab99` |
| `p3s.json` | 757 B | `c954cabd76088fee6893ee0232a3096c8bb41e4351e0006d12f853fef318966d` |

# Official Evolution X Maintainership & Code of Conduct TODO (`p3s`)

Checklist to bring the Samsung Galaxy S21 Ultra Exynos (`SM-G998B` / `p3s`) Evolution X 12.5 (Android 17 `cnb`) port into full compliance with the **Evolution X Code of Conduct** and official CI/CD onboarding requirements.

---

## 1. Zero ROM Source Modifications (Clause 2, Act 1)

Official builds compile on unmodified Evolution X source via Evolution X's CI/CD server (Clause 3, Act 6.1).

- [x] **Submit upstream PR to `Evolution-X/frameworks_base`** — **MERGED** as [`Evolution-X/frameworks_base#130`](https://github.com/Evolution-X/frameworks_base/pull/130) (`04287d168358adb85c67e77cf897dadf1eec216f`, `AxDialogBlurController: Guard against null WindowManager`). Local `frameworks_base.patch` removed.
- [x] **Submit upstream PR to `Evolution-X/frameworks_opt_telephony`** — opened [`Evolution-X/frameworks_opt_telephony#3`](https://github.com/Evolution-X/frameworks_opt_telephony/pull/3) (`SubscriptionManagerService: Keep disabled physical SIMs selectable when eUICC is unavailable`). Remove local patch once merged upstream.
- [x] **Drop `project-patches/prebuilts_misc.patch`** — `vendor/lineage/config/common.mk` already sets `PRODUCT_SOURCE_ROOT_DIRS += -prebuilts/misc/protobuf_vendorcompat`, so zero edits to `prebuilts/misc` are required.
- [ ] Verify `repo status` shows **zero** modified files across all core Evolution X / AOSP repositories before submitting official trees.

---

## 2. Standalone Public Repositories & Authorship (Clause 4, Acts 1–3)

Evolution X's CI/CD builds directly from public repositories synced via `evolution.dependencies` (without `apply-patches.sh` or `samfirm.py`).

- [x] **Fork & publish clean standalone repositories** under **[`github.com/EvolutionXS21UE`](https://github.com/EvolutionXS21UE)** (branch `cnb`) with full upstream git history and original commit authorship preserved (`sino-Git379`, `exy2100`, `FlopKernel-Series`, `LineageOS`, `krazey`):
  - `device/samsung/p3s` → [`EvolutionXS21UE/device_samsung_p3s`](https://github.com/EvolutionXS21UE/device_samsung_p3s) (with `evolution.dependencies`)
  - `device/samsung/universal2100-common` → [`EvolutionXS21UE/device_samsung_universal2100-common`](https://github.com/EvolutionXS21UE/device_samsung_universal2100-common) (with `evolution.dependencies`)
  - `kernel/samsung/universal2100` → [`EvolutionXS21UE/kernel_samsung_universal2100`](https://github.com/EvolutionXS21UE/kernel_samsung_universal2100) (FloppyKernel `5.4.305` Vanilla + Android 17 / `p3s` commits)
  - `hardware/samsung` → [`EvolutionXS21UE/hardware_samsung`](https://github.com/EvolutionXS21UE/hardware_samsung)
  - `hardware/samsung_slsi-linaro/exynos` → [`EvolutionXS21UE/hardware_samsung_slsi-linaro_exynos`](https://github.com/EvolutionXS21UE/hardware_samsung_slsi-linaro_exynos)
  - `device/samsung_slsi/sepolicy` → [`EvolutionXS21UE/device_samsung_slsi_sepolicy`](https://github.com/EvolutionXS21UE/device_samsung_slsi_sepolicy)
  - `vendor/samsung/p3s` → [`EvolutionXS21UE/vendor_samsung_p3s`](https://github.com/EvolutionXS21UE/vendor_samsung_p3s) (extracted from `G998BXXSJHZC2`)
  - `vendor/samsung/universal2100-common` → [`EvolutionXS21UE/vendor_samsung_universal2100-common`](https://github.com/EvolutionXS21UE/vendor_samsung_universal2100-common)
- [x] Confirm **all** device, vendor, and kernel trees are **public** (no private repos, Clause 4 Act 2).
- [x] Confirm **zero proprietary blobs** are committed inside device trees (Clause 4 Act 6) and **zero proprietary APKs** are bundled without approval (Clause 4 Act 5).
- [ ] Confirm **Dolby Atmos (`org.lineageos.dap` + `libswdap.so`)** approval with Evolution X Core/Project Members under Clause 4 Act 5.1 (or remove cleanly if requested).
- [ ] Verify a completely clean `breakfast p3s && m evolution` syncs and builds end-to-end **without** any external patch scripts.

---

## 3. Official Build Flags, Signing & CI/CD (Clause 2 Act 5, Clause 3 Act 6.1, Clause 4 Act 4)

- [ ] Add `EVO_BUILD_TYPE := OFFICIAL` to device Makefile (`lineage_p3s.mk` / `evolution_p3s.mk`) and `export EVO_BUILD_TYPE=OFFICIAL` when switching to official (Clause 4 Act 4).
- [ ] Keep kernel strictly **Vanilla** (no KernelSU, Magisk, or root privilege escalation embedded — Clause 2 Act 5).
- [ ] Once accepted, migrate device/kernel trees under `Evolution-X-Devices` (Clause 4 Act 1) and build official releases strictly through **Evolution X's CI/CD server** (no self-built official ZIPs — Clause 3 Act 6.1).
- [ ] Keep signing keys and Maintainers Group messages strictly confidential (Clause 6 Acts 1–2).

---

## 4. Hardware Verification & Unofficial Soak Testing (Clause 2 Act 6, Clause 3 Act 3)

- [x] Boot & verify Enforcing SELinux (`0` AVCs, `0` crashes) on physical `SM-G998B` (HW rev 22).
- [x] Verify WQHD+ 120 Hz display, Mali-G78 Vulkan RenderEngine, Codec2 AIDL, Health/Thermal/Charging Control, SSP sensors, 5 camera devices, 5 GHz Wi-Fi, BT, NFC, Haptics, Fingerprint HAL, and VoLTE/IMS stack live on device.
- [x] Verify **audio playback fix** (removal of unsupported `haptic` mixPort in `audio_policy_configuration.xml`) + **SoundBoosterPlus speaker EQ** live on physical `SM-G998B` — confirmed ringtone crackling resolved and speaker sound improved.
- [x] Verify **QBT2608 ultrasonic fingerprint** enrollment (0%→100%), lockscreen unlock (`accept:1`), and **cold-reboot template persistence** (`Matched: true`) under Enforcing SELinux + **disabled physical SIM visibility** (`dumpsys isub`) on physical `SM-G998B`.
- [ ] Flash updated `system_ext.img` / full build containing `BiometricService` Direct Boot + `isKeyguardLocked()` post-reboot FoD race fix & remaining upstream `exy2100` improvements (AoD UDFPS default, Wi-Fi regdomain `"99"`, AoD wake brightness, Aperture 1080p60, NFC eSE `/data/nfc`).
- [ ] Test end-to-end voice calls (VoLTE/VoWiFi + speakerphone/earpiece/BT SCO), camera photo/video capture across all lenses, GPS lock, and USB-C audio/MTP/ADB.
- [x] Publish updated unofficial release (`v12.5-20261224-p3s`) on GitHub Releases.
- [ ] Post an unofficial XDA Developers thread for community feedback prior to official onboarding.

---

## 5. Ongoing Maintainer Commitments (Clauses 1, 3, 6, 8, 9, 10)

- [ ] Personally test every build on physical `SM-G998B` before release (Clause 3 Act 3).
- [ ] Publish official updates at least once every **2 months** (Clause 3 Act 7), following `p3s: MM/DD/YYYY Update` / `OTA: Add p3s as Official Device` PR conventions (Clause 3 Act 4).
- [ ] Wait for CDN sync before submitting OTA PRs or public announcements (Clause 3 Act 1 / Clause 9 Act 3); never use ad shorteners or Pling (Clause 0 Act 1 / Clause 10 Act 1).
- [ ] Stay active on Evolution X Discord and moderate the official `p3s` device forum thread (Clause 6 Acts 3–4, Clause 8 Act 1).

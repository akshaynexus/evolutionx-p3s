# Installing Evolution X Android 17 (`cnb`) on Samsung Galaxy S21 Ultra Exynos (`p3s`)

> **WARNING — Do not flash automatically or without verified backups.**
> Build verification (`COMPATIBLE`, `Package Complete`, `Build Succeeded`) is **not** physical-device verification. See [`HARDWARE_STATUS.md`](HARDWARE_STATUS.md) for all known limitations before deciding to flash.

## Supported Hardware

- **Model:** Samsung Galaxy S21 Ultra 5G Exynos — **`SM-G998B`** / **`SM-G998B/DS`**
- **Codename:** **`p3s`** (Exynos 2100 / `universal2100`)
- **Not supported:** `o1s` (S21), `t2s` (S21+), `r9s` (S21 FE), Snapdragon `p3q` (`SM-G998U/W/0/N`), or `p3sx`.

## Prerequisites

1. **Unlocked bootloader** (OEM Unlock enabled in Developer Options and unlocked via Download mode).
2. **Matching stock firmware base:** **`G998BXXSJHZC2`** (`AP`, `BL`, `CP`, `CSC` from official Samsung FUS for `SM-G998B`). Do **not** mix bootloader (`BL`), modem (`CP`), or older vendor firmware across major revisions.
3. **Full off-device backups:**
   - Back up all user data, photos, and authenticator keys.
   - Back up **`EFS`** and calibration partitions before making any changes.
   - Keep a copy of the complete matching stock `G998BXXSJHZC2` Odin package as a known-good restore path.
4. **Host tools:** `adb`, Odin / Heimdall (for flashing recovery / `vbmeta` in Download mode).

## Build Outputs

A completed build produces:
- `EvolutionX-17.0-YYYYMMDD-p3s-12.5-Unofficial.zip` (flashable ROM package)
- `recovery.img` (Evolution X / Lineage recovery)
- `boot.img`, `vendor_boot.img`, `dtbo.img`, `vbmeta.img` (matching partition images)

Always verify checksums against `artifacts-SHA256SUMS` and run `unzip -t` on the ROM ZIP before transferring to the device.

## Installation Steps (Clean Install)

1. **Verify stock firmware base:** confirm the device is on matching `G998BXXSJHZC2` (`BL`/`CP`).
2. **Flash recovery & vbmeta via Download Mode (Odin / Heimdall):**
   - Package `recovery.img` and `vbmeta.img` into an Odin `.tar` (or flash with Heimdall) matching `p3s` partition slots.
   - Immediately hold **Volume Up + Power** (with USB connected) as the device reboots so Samsung's stock OS does not overwrite recovery.
3. **Format Data in Recovery:**
   - In Evolution X / Lineage Recovery: **Factory reset** -> **Format data/factory reset** (required when coming from stock One UI or another ROM to initialize clean FBE encryption).
4. **Sideload Evolution X:**
   - Select **Apply update** -> **Apply from ADB**.
   - On your computer:
     ```bash
     adb sideload EvolutionX-17.0-YYYYMMDD-p3s-12.5-Unofficial.zip
     ```
   - Note: `WITH_GMS=true` is built into the ROM; do **not** flash a separate GApps package on top of a GMS build.
5. **Reboot:**
   - Return to the main menu and choose **Reboot system now**.
   - First boot typically takes 2–5 minutes.

## Post-Flash Diagnostics (Non-Destructive)

On `userdebug` builds with USB debugging enabled:
```bash
adb shell getprop ro.product.device
adb shell getprop ro.build.fingerprint
adb shell getenforce
adb shell dumpsys display | grep -E 'uniqueId|mActiveMode'
adb shell dumpsys audio
adb shell dumpsys sensorservice
adb shell dumpsys fingerprint
adb shell dmesg | grep -iE 'avc|cfi|abox|cs40l|qbt|ssp'
```

## Restoring Stock

If the device fails to boot or exhibits blocking issues, reboot to Download Mode and flash the complete matching stock **`G998BXXSJHZC2`** Odin set (`BL` + `AP` + `CP` + `CSC`).

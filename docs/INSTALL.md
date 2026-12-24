# Installing Evolution X Android 17 (`cnb`) on Samsung Galaxy S21 Ultra Exynos (`p3s`)

> **WARNING — Do not flash automatically or without verified backups.**
> Full Android 17 OS boot under Enforcing SELinux has been verified on a physical `SM-G998B` (HW rev 22, `G998BXXSJHZC2`), while several `v12.5-20261224-p3s` fixes and subsystems remain pending full soak testing. See [`HARDWARE_STATUS.md`](HARDWARE_STATUS.md) before flashing.

## Supported Hardware

- **Model:** Samsung Galaxy S21 Ultra 5G Exynos — **`SM-G998B`** / **`SM-G998B/DS`**
- **Codename:** **`p3s`** (Exynos 2100 / `universal2100`)
- **Not supported:** `o1s` (S21), `t2s` (S21+), `r9s` (S21 FE), Snapdragon `p3q` (`SM-G998U/W/0/N`), or `p3sx`.

## Prerequisites

1. **Unlocked bootloader:** Enable **OEM Unlocking** in Developer Options, then unlock the bootloader in Download Mode *(unlocking factory-resets the phone)*.
2. **Matching stock firmware base:** Your device should be on stock **`G998BXXSJHZC2`** (`BL` / `CP`) from official Samsung FUS for `SM-G998B` so bootloader and modem match the extracted vendor blobs. Do **not** mix bootloader/modem across major revisions.
3. **Full off-device backups:**
   - Back up all personal data, photos, and authenticator keys.
   - Back up **`EFS`** and calibration partitions if you have root/recovery access.
   - Keep a copy of the complete matching stock **`G998BXXSJHZC2`** Odin package (`BL`, `AP`, `CP`, `CSC`) as a known-good restore path.
4. **PC tools:**
   - **ADB (`adb`)** from Android Platform-Tools.
   - **Windows:** **Odin3** + Samsung USB Drivers.
   - **Linux:** **Heimdall** (`heimdall`).

---

## Step 1: Download the Release

**Option A — SourceForge (Recommended — single unsplit ROM ZIP, no rejoining needed):**

Download from **[SourceForge (`v12.5-20261224-p3s`)](https://sourceforge.net/projects/evolutionx-p3s/files/v12.5-20261224-p3s/)**:
- **Required for everyone:** `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip` and `SHA256SUMS`
- **For Windows (Odin):** `recovery-vbmeta-odin.tar` *(pre-packaged `recovery.img` + `vbmeta.img`)*
- **For Linux (Heimdall):** `recovery.img` and `vbmeta.img`

Verify the SHA-256 of `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip` matches `90118997140790b2e6378819c0fb828f0a4bd66fbd8cc73653477c929235c915` (`sha256sum -c --ignore-missing SHA256SUMS`), then skip straight to **Step 2**.

**Option B — GitHub Releases Mirror (split `.part00`/`.part01` ZIP):**

Download from **[GitHub Releases (`v12.5-20261224-p3s`)](https://github.com/akshaynexus/evolutionx-p3s/releases/tag/v12.5-20261224-p3s)**:

- **Required for everyone:**
  - `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part00`
  - `EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part01`
  - `SHA256SUMS`
- **For Windows (Odin):** `recovery-vbmeta-odin.tar` *(pre-packaged `recovery.img` + `vbmeta.img`)*
- **For Linux (Heimdall):** `recovery.img` and `vbmeta.img`
- *(Optional rescue/modding images also attached: `boot.img`, `vendor_boot.img`, `dtbo.img` — all of these are already included inside the main ROM ZIP.)*

### Rejoin the split ROM ZIP (GitHub Mirror only)

GitHub Releases caps single files at 2 GiB, so the 2.9 GiB ROM ZIP is split into `.part00` and `.part01`. Reassemble it in the folder where you downloaded the files:

**Linux / macOS:**
```bash
cat EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part00 \
    EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part01 \
    > EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip

sha256sum -c --ignore-missing SHA256SUMS
unzip -t EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip
```

**Windows (Command Prompt — `cmd.exe`):**
```cmd
copy /b EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part00+EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip.part01 EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip
certutil -hashfile EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip SHA256
```

Verify the SHA-256 of the rejoined ZIP matches `90118997140790b2e6378819c0fb828f0a4bd66fbd8cc73653477c929235c915` before continuing.

---

## Step 2: Flash Recovery & `vbmeta` via Samsung Download Mode

Samsung devices do **not** use standard Android `fastboot`; use **Download Mode** with Odin or Heimdall.

1. **Enter Download Mode:**
   - Power the phone completely off.
   - Hold **Volume Up + Volume Down** while plugging the USB cable into your PC.
   - Press **Volume Up** once on the warning screen to enter Download Mode.

2. **Flash `recovery.img` + `vbmeta.img`:**
   - **Windows (Odin3):**
     1. Open Odin3 and confirm the phone shows up in `ID:COM`.
     2. Click **`AP`** and select **`recovery-vbmeta-odin.tar`**.
     3. Open the **Options** tab and **uncheck `Auto Reboot`**.
     4. Click **Start** and wait for `PASS!`.
   - **Linux (Heimdall):**
     ```bash
     heimdall flash --RECOVERY recovery.img --VBMETA vbmeta.img --no-reboot
     ```

3. **Boot straight into Evolution X Recovery *(critical!)*:**
   - Keep the USB cable connected.
   - Hold **Volume Down + Power** (~7 seconds) until the screen turns black, then **immediately** switch to holding **Volume Up + Power** until Evolution X / Lineage Recovery appears.
   - *(If One UI boots instead, Samsung automatically restores stock recovery and you must repeat Step 2.)*

---

## Step 3: Format Data & Sideload Evolution X (Clean Install)

1. **Format Data (required when coming from stock One UI or another ROM):**
   - In Recovery: **Factory reset** → **Format data/factory reset** → confirm.
   - *(Initializes clean FBE encryption; skips this step only when dirty-flashing an update over an existing install of this exact ROM.)*

2. **Sideload the Evolution X ZIP:**
   - In Recovery: **Apply update** → **Apply from ADB**.
   - On your PC:
     ```bash
     adb sideload EvolutionX-17.0-20261224-p3s-12.5-Unofficial.zip
     ```
   - Wait ~3–5 minutes. `adb` normally completes at **`47%`** with `Total xfer: 1.00x` — that is normal and indicates success.
   - **Do NOT flash GApps:** `WITH_GMS=true` (Google Play Services & Play Store) is already built into the ROM.

3. **Reboot:**
   - Return to the main menu and select **Reboot system now**.
   - First boot typically takes **2–5 minutes**.

---

## Updating Later (OTA & Dirty Flashing)

Because this is an **Unofficial** build (`EVO_BUILD_TYPE=Unofficial`), updates do **not** come from Evolution X’s official OTA servers — **you** control updates:

- **Recommended (Dirty Flash via ADB Sideload):**
  1. Reboot into Evolution X Recovery (**Power off** → hold **Volume Up + Power** with USB connected).
  2. Choose **Apply update** → **Apply from ADB** → `adb sideload EvolutionX-17.0-YYYYMMDD-p3s-12.5-Unofficial.zip`.
  3. **Do NOT format data** — your apps, accounts, and data stay intact.
  4. Choose **Reboot system now**.
- **Optional Self-Hosted In-App Updater:** To enable **Settings → System → System updates**, host the single unsplit ROM ZIP on a file host without a 2 GiB limit (such as SourceForge or Cloudflare R2), point the Updater overlay URL to a hosted `p3s.json` (generated automatically per build), and publish the updated `p3s.json` with each release.

---

## Optional: Improved Camera Quality with GCam (BigKaka AGC)

AOSP's built-in Aperture app performs basic single-frame capture. Because this ROM runs stock `G998BXXSJHZC2` `libexynoscamera3.so` with `RAW`, `OIS`, VL53L5 laser AF, and all 5 hardware lenses exposed (`0` main, `1` front, `2` ultrawide, `50` 10× telephoto, `52` 3× telephoto), installing **BigKaka AGC** as a normal user app gives much better HDR+ / Night Sight / telephoto quality while keeping the ROM itself 100% Evolution X Code of Conduct compliant.

An optional ADB helper script is included in [`scripts/install-gcam.sh`](../scripts/install-gcam.sh):

```bash
# Recommended for Android 17 (BigKaka AGC 9.6 _scan3d)
./scripts/install-gcam.sh

# Or AGC 8.4 (_scan3d) + S21 Ultra Exynos config (S21U-Exynos-Coffee-Conf-V2.agc)
./scripts/install-gcam.sh --variant agc84

# Pass -s <SERIAL> if multiple ADB devices are connected
./scripts/install-gcam.sh -s <SERIAL>
```

---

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

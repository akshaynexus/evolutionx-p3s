# Installing Evolution X Android 17 (`cnb`) on Samsung Galaxy S21 Ultra Exynos (`p3s`)

> **WARNING — Do not flash automatically or without verified backups.**
> Full Android 17 OS boot under Enforcing SELinux has been verified on a physical `SM-G998B` (HW rev 22, `G998BXXSJHZC2`), while several `v12.5-20261224-p3s` fixes and subsystems remain pending full soak testing. See [`HARDWARE_STATUS.md`](HARDWARE_STATUS.md) before flashing.

## Supported Hardware

- **Model:** Samsung Galaxy S21 Ultra 5G Exynos — **`SM-G998B`** / **`SM-G998B/DS`**
- **Codename:** **`p3s`** (Exynos 2100 / `universal2100`)
- **Korean Galaxy S21 Ultra (`SM-G998N`)** — The separate [`p3sks` channel](https://evolutionx.appaiproxy.com/p3sks) has no verified release. The ZIP checks for `p3s`, which does not establish model compatibility. Do not flash this release or the SM-G998B firmware on an SM-G998N.
- **Other unsupported devices** include `o1s` (S21), `t2s` (S21+), `r9s` (S21 FE), Snapdragon `p3q` models and `p3sx`.

## Recovery choice

Use Evolution X Recovery for the steps below. The [experimental Ultra Fox alternative](ULTRAFOX.md) has separate SM-G998B and SM-G998N builds with the original contributors credited. Neither has been verified on this ROM on a phone. Its recovery-only packages contain no `vbmeta` and cannot replace the first-install files below.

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

This example uses the December 26 international build. Download [the complete SM-G998B / DS ROM ZIP](https://evolutionx.appaiproxy.com/v12.5-20261226-p3s/EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip) and get the matching files from [SourceForge](https://sourceforge.net/projects/evolutionx-p3s/files/v12.5-20261226-p3s/). SourceForge also carries the same ZIP if you need a second host.

- Everyone needs `SHA256SUMS` and the ROM ZIP.
- Windows users need `recovery-vbmeta-odin.tar`.
- Linux users need `recovery.img` and `vbmeta.img`.

On Linux run `sha256sum -c --ignore-missing SHA256SUMS`. On Windows run `certutil -hashfile EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip SHA256`. Check the ZIP against this SHA-256 from the original release.

```text
566d9a51ac47160010f144ed75d30577a2d3b2d6536272d0b35726f63540a578
```

This unofficial build uses public Android test keys. Verify the source and checksum of every download. Use files from the same model and release.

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
     adb sideload EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip
     ```
   - Wait ~3–5 minutes. `adb` normally completes at **`47%`** with `Total xfer: 1.00x` — that is normal and indicates success.
   - **Do NOT flash GApps:** `WITH_GMS=true` (Google Play Services & Play Store) is already built into the ROM.

3. **Reboot:**
   - Return to the main menu and select **Reboot system now**.
   - First boot typically takes **2–5 minutes**.

---

## Updating later

The December 24 and 26 builds still check the official Evolution X feed. Installing a build that includes the new Updater requires **one manual upgrade**. The December 26 mirror is the original ZIP. Downloading it again will leave the old Updater in place.

1. Back up your data. Check [the international release notes](https://evolutionx.appaiproxy.com/p3s) for the first build with the new Updater and verify its checksum.
2. For a compatible upgrade from this same international ROM, boot Evolution X Recovery and select **Apply update → Apply from ADB**. Run `adb sideload` with the new ZIP filename. Skip the factory reset for a supported in-place upgrade. Follow any signing or firmware migration instructions for that release.
3. After reboot, use **Settings → System → System updates** to check for newer builds. The Updater downloads one file, can resume interrupted downloads and checks its size, SHA-256 and Android package signature before installation.

Keep the phone charged and retain the backup until you have verified that the new build boots. Stop if the model, firmware or signature check fails.

---

## Optional camera apps

Use the bundled **Aperture** camera first. Google's [Pixel Camera](https://play.google.com/store/apps/details?id=com.google.android.GoogleCamera) targets Pixel phones. Version `11.3.038.1034874806.21` rejected this S21 Ultra at startup and triggered Google Photos restarts. It was absent from the December 24 GApps package. If Android restores this app and the crash returns, remove that version and choose Aperture or a compatible port. Keep working camera apps and your Photos data.

The optional [ADB helper](../scripts/install-gcam.sh) installs BigKaka AGC as a user app. It requires Android SDK Platform Tools, Build Tools (`aapt2` or `aapt`) and `unzip`. Automatic downloads also require `curl`. It checks the APK manifest for the known failing package and version before installing. That check cannot guarantee compatibility or authenticate a third-party download. Use a source you trust. The auxiliary camera IDs are 50 and 52.

```bash
# BigKaka AGC 9.6 _scan3d
./scripts/install-gcam.sh

# Or AGC 8.4 (_scan3d) + S21 Ultra Exynos config (S21U-Exynos-Coffee-Conf-V2.agc)
./scripts/install-gcam.sh --variant agc84

# Pass -s <SERIAL> if multiple ADB devices are connected
./scripts/install-gcam.sh -s <SERIAL>
```

---

## Post-Flash Diagnostics (Non-Destructive)

Start with `python3 scripts/check_device.py` for a [redacted diagnostic summary](HARDWARE_STATUS.md#collect-a-diagnostic). Keep raw logs from the commands below private.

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

# Installing unofficial Evolution X 12.5 on the Galaxy S21 Ultra Exynos

## Switch to the privately signed build

The January 3, 2027 builds replace the public Android test keys. The December Updater rejects the new signer before starting recovery. Changing recovery alone cannot change the keys trusted by that Updater. The December feeds remain separate.

Changing keys does not itself erase data. Keeping data across this change of platform, app and module keys has yet to be tested on either phone. We recommend a clean install if you choose to switch. **Formatting erases your data.** Boot, display switching, fingerprint and USB OTG still need phone testing.

1. Back up personal files and authenticator codes off the phone. Keep matching stock firmware available. Check Product Name in Samsung Download Mode and confirm the [firmware for your model](#pick-your-phone).
2. Open the signed guide for [Global SM-G998B or SM-G998B/DS](https://evolutionx.appaiproxy.com/p3s) or [Korean SM-G998N](https://evolutionx.appaiproxy.com/p3sks). Select **First install**. Get the full ROM, its recovery and vbmeta, and `SHA256SUMS` from that page. Verify the files against the [published hashes](../ota/signed.json). Keep them separate from December downloads.
3. Flash the new recovery and vbmeta using the matching Odin TAR or both Heimdall images. Boot directly into that recovery. Select **Factory reset → Format data/factory reset**. Choose **Apply update → Apply from ADB** and sideload the full signed ZIP shown on the page. Stop on any model or firmware error. This recovery does not check ZIP signatures, so compare the SHA-256 before you sideload.
4. Wait for recovery to report success. Boot with the bundled 5.4 kernel before trying the optional 5.10 alpha. Keep the signed ROM and matching 5.4 restore ZIP on your computer. Use the restore ZIP before updating if you install the alpha.
5. Once on the private-key release, check **Settings → System → System updates** for future signed releases.

Root is optional. Use the [KernelSU Next packages for this release](KERNELSU.md#private-key-builds), or patch this release’s own `boot.img` with Magisk and check it with [check_boot.py](../scripts/check_boot.py). Neither has been tested on a phone.

## December 29 archive

The filenames, checksums, root packages and in-place update instructions below apply only to the December releases. Never use them to switch keys.

**December 29, 2026 · Android 17 · Google apps included.** Both builds use public Android test keys. See [phone reports for each model](HARDWARE_STATUS.md#december-29-releases), including the international issues that need retesting.

**Korean Beta · SM-G998N.** A tester confirmed a clean boot and good results at WQHD+ (1440p). Keep this setting. Switching to FHD+ can leave only a corner of the screen usable. If it happens, return to WQHD+ in **Settings → Display → Screen resolution**.

Flashing FloppyKernel 2.0 (Linux 5.10) is an optional, unsupported experiment. The [tester](https://xdaforums.com/t/rom-17-unofficial-p3s-evolution-x-12-5-for-samsung-galaxy-s21-ultra-5g-exynos.4815060/post-90884843) got full-screen FHD+ back but lost fingerprint and USB OTG. Keep the bundled kernel if you rely on either. Back up first and keep the full matching Korean ROM and recovery available. The installer can also replace `vendor_boot` and `dtbo`, so a BOOT-only restore is insufficient.

## Pick your phone

Confirm **Product Name in Samsung Download Mode**. Both variants can report `p3s` in Android. Keep the entire set of files for one variant and date in its own directory. Never cross-flash the two models.

| Phone | Downloads and matching files | Bootloader | Modem |
| --- | --- | --- | --- |
| International SM-G998B or SM-G998B/DS | [p3s](https://evolutionx.appaiproxy.com/archive/p3s) · [SourceForge](https://sourceforge.net/projects/evolutionx-p3s/files/p3s/v12.5-20261229-p3s/) · [Notes](../ota/changelogs/p3s.txt) | `G998BXXSJHZC2` | `G998BXXSJHZA6` |
| Korean SM-G998N | [p3sks](https://evolutionx.appaiproxy.com/archive/p3sks) · [SourceForge](https://sourceforge.net/projects/evolutionx-p3s/files/p3sks/v12.5-20261229-p3sks/) · [Notes](../ota/changelogs/p3sks.txt) | `G998NKSSCHZA9` (KOO) | `G998NKOSCHZA5` |

Stop for Snapdragon variants, S21, S21+, S21 FE, `p3sx`, or any other model. If already on this ROM, see [Updating later](#updating-later). Coming from Samsung One UI or another ROM requires a clean installation.

## Before you start

1. **Back up off the phone.** Unlocking and formatting erase data. Save photos, authenticator keys and your files. Retain a complete matching Samsung firmware package and any existing device-specific EFS backup. Never restore EFS from another phone.
2. Check the bootloader and modem against the table. Use an unlocked bootloader. If necessary, enable OEM unlocking in Developer options and follow the phone’s unlock flow in Download Mode. Stop if the device does not support unlocking or Knox Guard restricts custom binaries. Custom software can permanently trip Knox. Do not relock the phone with a custom boot chain.
3. Install [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools) on a computer. Use Odin3 and the [Samsung USB driver](https://developer.samsung.com/android-usb-driver) on Windows or [Heimdall](https://github.com/Benjamin-Dobell/Heimdall) on Linux.
4. For the first installation use **Evolution X Recovery**. The [experimental Ultra Fox builds](ULTRAFOX.md) are separate, recovery-only files. They contain no vbmeta and have not been validated on either release.

## Download and verify

Download the ROM ZIP and `SHA256SUMS`. For first installation also get `recovery-vbmeta-odin.tar` on Windows, or both `recovery.img` and `vbmeta.img` on Linux. Other images are for advanced use and are unnecessary for a normal update.

Check each file against the independent [international checksums](../ota/checksums/v12.5-20261229-p3s.sha256) or [Korean checksums](../ota/checksums/v12.5-20261229-p3sks.sha256). For the December 29 ZIPs the SHA-256 values are

```text
511b9d40619b2bdfeffaab939feae2402086dcb3fcfeaf4caf56053a60430b37  EvolutionX-17.0-20261229-p3s-12.5-Unofficial.zip
91e4f0e587c8f5b9ddfad91262d757901d675f37985d4e3b1951d33ad2f4b67c  EvolutionX-17.0-20261229-p3sks-12.5-Unofficial.zip
```

On Linux run `sha256sum -c --ignore-missing SHA256SUMS`. Require an `OK` for every file you intend to use. In PowerShell run `Get-FileHash *.zip,*.tar,*.img,*.json -Algorithm SHA256 | Format-List` and compare each digest. A signature with a public test key alone does not identify the publisher.

## First install

1. With the phone off, hold **Volume Up + Volume Down** while connecting USB to the computer. Press Volume Up once at the warning. Check the model again. Samsung uses Download Mode here and lacks the usual bootloader fastboot interface.
2. Flash the matching recovery and vbmeta.
   - On Windows, wait for the Odin `ID:COM` connection. Choose the recovery TAR under **AP**. Turn off **Auto Reboot**, leave **Re-Partition** off and wait for **PASS**.
   - On Linux, confirm the partition names. In a fresh Download Mode session run `heimdall flash --RECOVERY recovery.img --VBMETA vbmeta.img --no-reboot`. If continuing directly after a successful `heimdall print-pit --no-reboot` in that same session, add `--resume` after `flash`.
3. Keep the cable connected. Hold Volume Down + Power until the display goes black, then immediately switch to Volume Up + Power until Evolution X Recovery appears. If One UI starts it can restore stock recovery.
4. Select **Factory reset → Format data/factory reset** and confirm. This erases user data.
5. In **Apply update → Apply from ADB**, sideload **only the matching ZIP**.
   - International only — `adb sideload EvolutionX-17.0-20261229-p3s-12.5-Unofficial.zip`
   - Korean only — `adb sideload EvolutionX-17.0-20261229-p3sks-12.5-Unofficial.zip`
6. Wait for **recovery to report success**. The host may stop near 47%. A percentage alone is insufficient. Stop on any model, firmware, signature or installation error. Google apps are included. Select **Reboot system now** after success.

## Updating later

**Stay within the same signing channel.** To switch from test keys, follow the [clean install above](#switch-to-the-privately-signed-build).

Back up first. The December 24 and 26 international builds require one manual update to get this project’s Updater. Boot Evolution X Recovery, choose **Apply update → Apply from ADB** and sideload the verified international ZIP as above. Skip formatting for a compatible in-place update of this exact ROM. The December 28 international build can check **Settings → System → System updates**. December 29 is the first public Korean release.

Keep the backup until boot and data checks succeed. Follow any signing or firmware migration instructions in future releases. If you use a modified kernel, read the root notes before updating.

## Optional root

**Experimental and unsupported by [upstream Evolution X](https://wiki.evolution-x.org/installing-evolution-x).** No root tool is bundled. Neither method has passed phone testing on these builds. Choose one. Start on a working, unlocked December 29 installation with an off-device backup and a recovery plan. Expect data loss, permanent Knox changes and possible failures of payments, DRM and banking apps. There is no promise of a particular Play Integrity result.

### Magisk on this custom ROM

These are **experimental steps for an already working December 29 custom ROM**. They combine [Magisk's image patcher](https://topjohnwu.github.io/Magisk/install.html#patching-images) with Samsung Download Mode. See the [/e/OS community example](https://community.e.foundation/t/howto-install-magisk-with-heimdall/48048). The upstream [Samsung instructions](https://topjohnwu.github.io/Magisk/install.html#samsung-devices) cover firmware AP patching and require a full wipe on first installation. Flashing stock AP here replaces Evolution X. Keep this procedure separate from One UI.

#### Patch on your phone

1. Confirm the **unmodified** ROM already boots, unlocks encrypted data and supports calls and Wi-Fi. Keep a verified backup. Download the matching original `boot.img` and [the offline checker](../scripts/check_boot.py) to a clean folder on your computer. Save an untouched copy separately. Both images contain a ramdisk with `init` and use boot header v3. Neither ZIP supplies a separate init_boot image.
2. Run the matching command below with Python 3.10 or later. Use `py -3` instead of `python3` in Windows PowerShell. The checker pins each original SHA-256. It cannot determine which phone is connected.
   - SM-G998B / DS — `python3 check_boot.py p3s boot.img`
   - SM-G998N — `python3 check_boot.py p3sks boot.img`
3. Install the standard `Magisk-v31.1.apk` from [topjohnwu’s release](https://github.com/topjohnwu/Magisk/releases/tag/v31.1) on this same phone. Its SHA-256 is `89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7`. Stop unless **Ramdisk** says **Yes**. Never use a prepatched image or patch on another device.
4. Enable USB debugging temporarily and authorize your computer. Confirm `adb devices` lists only your phone. Run `adb push boot.img /sdcard/Download/evox-boot.img`. In Magisk use **Install → Patch firmware / image → Select from storage** (or **Select and Patch a File**). Select `evox-boot.img` and keep **Recovery Mode off**.
5. After success, replace `OUTPUT.img` with the exact filename printed by Magisk. Use `adb shell sha256sum /sdcard/Download/OUTPUT.img` and `adb pull /sdcard/Download/OUTPUT.img magisk-patched.img`. Compare the phone hash with the patched hash printed below. Stop on any error or mismatch.

#### Windows with Odin

Run both commands for **one** model. The first prepares the original for rollback. The second checks the patched copy and prepares a separate uncompressed TAR. Each archive must list only `boot.img` at its root. Keep the two files distinct.

```powershell
# International SM-G998B or SM-G998B/DS only
py -3 check_boot.py p3s boot.img --odin
py -3 check_boot.py p3s boot.img --patched magisk-patched.img --odin
tar.exe -tf p3s-20261229-magisk-boot.tar
```

```powershell
# Korean SM-G998N only
py -3 check_boot.py p3sks boot.img --odin
py -3 check_boot.py p3sks boot.img --patched magisk-patched.img --odin
tar.exe -tf p3sks-20261229-magisk-boot.tar
```

Enter Download Mode as in [First install](#first-install). Recheck the model, unlock status and Odin **ID:COM**. Select the model’s `…-magisk-boot.tar` under **AP** only. Leave BL, CP, CSC and USERDATA empty. Keep **Re-Partition** and **Auto Reboot** off. Never use the recovery TAR for root. Select Start and wait for **PASS**. Stop on an error.

#### Linux with Heimdall

Check the patched copy with `python3 check_boot.py p3s boot.img --patched magisk-patched.img` for international, or `python3 check_boot.py p3sks boot.img --patched magisk-patched.img` for Korean. Enter Download Mode, confirm the model and unlocked state, then run `heimdall detect` and `heimdall print-pit --no-reboot`. Confirm **BOOT** maps to `boot.img`. Stop on any mismatch, USB error or uncertain session state. Never write a PIT.

Choose **one** command. [Heimdall requires `--resume`](https://github.com/Benjamin-Dobell/Heimdall/blob/master/heimdall/source/FlashAction.cpp#L49-L53) only when continuing a previous operation that left the device in Download Mode.

- Continuing immediately after the PIT read in the same session — `heimdall flash --resume --BOOT magisk-patched.img --no-reboot`
- After exiting and entering a fresh Download Mode session — `heimdall flash --BOOT magisk-patched.img --no-reboot`

#### Check the result and recover

- Only after a successful transfer, hold **Volume Down + Power** until the display goes black, then release both to boot Android. Complete any additional Magisk setup, reboot and verify the installed version. Leave modules off. Check `adb shell getenforce` for `Enforcing`. Test grant and denial with a trusted app after reboot. Disable USB debugging when finished.
- For a working Magisk installation, use its complete uninstall option and verify normal boot. See the [Magisk recovery FAQ](https://topjohnwu.github.io/Magisk/faq.html) for module issues. If **only BOOT changed** on this custom ROM and it fails to boot, try the exact unmodified December 29 BOOT for your installed model. In Odin use the saved `…-original-boot.tar` under AP only. In a fresh Heimdall session, after the same identity and PIT checks, use `heimdall flash --BOOT boot.img --no-reboot`. This rollback has not been tested on a phone. Never substitute a stock Samsung boot image.
- Stop if the modified partitions are uncertain, rollback fails, or recovery rejects a package. Use the complete matching ROM and recovery to restore a consistent installation, or [restore stock](#restoring-stock) as a last resort. Expect possible data loss. Leave vbmeta, vendor_boot and recovery alone during boot-only testing.
- Before an update, back up and return to a known working unmodified build. The full block OTA rewrites BOOT. There is no inactive-slot installation step. Boot the new unmodified release first and reassess compatibility. Never reuse a previous patched image or these version-specific checks on another build.

The checker runs locally and never flashes. It expects a full 64 MiB image, unchanged kernel and boot parameters, and Magisk boot ramdisk markers. It deliberately rejects other layouts, including a patch that also modifies the kernel. Passing these checks cannot establish who made a patch or that it will boot. The official v31.1 ARM64 tool unpacked and repacked the original images offline with matching kernel and decompressed ramdisk contents. Magisk installation, root and rollback still require phone tests.

### KernelSU Next

The regular ROM and its boot.img are unrooted. For this exact December 29 release, use the [model-specific install and restore ZIPs](KERNELSU.md#install-a-boot-update). Confirm a normal boot before attempting root. Make sure you have the matching restore ZIP off the phone. Use the [rollback procedure](KERNELSU.md#return-to-the-regular-kernel) to undo this kernel. Neither has been tested on hardware. Linux 5.4 needs a built-in driver. The standalone manager cannot root the regular ROM. [Building just the kernel](KERNELSU.md#build-just-the-kernel) is optional.

### What the other guides cover

- Community leads from the [XDA Evolution X thread](https://xdaforums.com/posts/90880216/) include a third-party kernel and a [connectivity report](https://xdaforums.com/posts/90879380/). A [LineageOS 24 Magisk report](https://xdaforums.com/posts/90867123/) concerns another ROM. None validates these December 29 images. Use the original upstream apps only.
- [The S21 Ultra Fox maintainer’s XDA draft](https://github.com/malick186/s21-ultra-fox-recovery/blob/r13.0-p3s-stable/docs/XDA.md) concerns recovery on an unlocked **SM-G998B** with a compatible recovery already installed. The reported recovery boot and decryption checks do not validate root or the Korean phone.
- [PixelOS’s older guide](https://github.com/PixelOS-AOSP/blog/blob/main/docs/guides/HowToRoot.md) describes sideloading a renamed Magisk APK through PixelOS Recovery. [Magisk now discourages this approach](https://topjohnwu.github.io/Magisk/install.html#custom-recovery). Do not bypass recovery signature checks.
- If only BOOT changed, restore your verified original using the same model and release. If modules or other partitions changed, use the matching unmodified full ROM and recovery to restore a consistent set. Keep stock partitions out of a custom installation. For a full return to stock use the complete model-specific firmware and expect data loss.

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

Use a complete official package for the model and bootloader revision identified in Download Mode. Restore the matching `BL`, `AP`, `CP` and `CSC` together. A clean restore erases data. Do not downgrade the bootloader, mix models or restore individual stock partitions over a modified system.

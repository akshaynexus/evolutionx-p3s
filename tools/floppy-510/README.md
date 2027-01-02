# FloppyKernel 2.0 for Evolution X 12.5

**Experimental · phone testing pending.** This branch builds a matched Android 17 ROM for each Exynos Galaxy S21 Ultra. Keep the published 5.4.305 build for normal use. Both models can identify as `p3s` in Android. Check the product name in Samsung Download Mode.

| Model | Build argument | Bootloader | Modem |
| --- | --- | --- | --- |
| SM-G998N | `p3sks` | `G998NKSSCHZA9` | `G998NKOSCHZA5` |
| SM-G998B and SM-G998B/DS | `p3s` | `G998BXXSJHZC2` | `G998BXXSJHZA6` |

The [SM-G998N report](https://xdaforums.com/t/rom-17-unofficial-p3s-evolution-x-12-5-for-samsung-galaxy-s21-ultra-5g-exynos.4815060/post-90884843) describes working FHD+ after a separate 5.10 flash, followed by loss of fingerprint and USB OTG. We do not have that ZIP or runtime logs. The changes below address problems found in the source. A phone test is needed to connect them to that specific failure.

## What changed

* **USB host mode.** On upstream 5.10 an OTG adapter can remain queued while the driver waits for a Samsung `usb_sl` notification. Evolution X controls USB data through `usb_data_enabled`. The AOSP path now accepts a host event without waiting for the Samsung notification, following the working 5.4 behavior. The [host test](../../tests/exynos-otg.py) checks pending events, detach, Android data controls and the One UI lock path.
* **Ultrasonic fingerprint.** The QBT2608 driver can lose a deferred probe, use a dummy power supply or release interrupt GPIOs after a successful request. The patch ties the sensor to the 1.8 V LDO24 supply, keeps the pins allocated, tracks its own power requests and waits for clocks and IRQs before exposing the device. Android applies `0660 system system` to both QBT nodes even if they appear late. The [driver test](../../tests/exynos-fingerprint.py) exercises real C functions with simulated suppliers. Authentication still runs through the secure fingerprint driver and TEEGRIS.
* **Device trees.** The old KOO overlays reference a 5.4 memory heap missing in 5.10. The new Korean boards reuse the native 5.10 base and carry Korean power, charging, MST, grip and calibration differences. [Board checks](boards.py) merge all eight Global and nine Korean overlays. They verify revision selection, USB and power routing, and QBT wiring starting at revision 16. The older prototype descriptions lack a QBT node.
* **Display.** The framebuffer composer uses `aosp_nodrm=1`. The [display test](../../tests/exynos-resolution.py) checks the ioctl layout and feeds the composer's requests through the 5.10 DRM bridge's decoder and mode selector. Its simulated connector covers 144 mode pairs with and without a fingerprint flag. This cannot test the physical panel or biometric authentication. In `mcd-panel-samsung-drv.c`, `exynos_drm_connector_check_seamless_modeset()` now excludes `vscan` from `SEAMLESS_MODESET_MRES` and routes `vscan` / NS↔HS differences through `SEAMLESS_MODESET_VREF` so 120↔60 Hz switches no longer reprogram DECON/DSC/DSIM sizes on unchanged resolution.
* **Scheduler.** `vendor/p3s.config` sets `CONFIG_PELT_UTIL_HALFLIFE_16=y` (matching Linux 5.4's 16 ms load ramp instead of 5.10's 32 ms default).
* **Boot and modules.** The kernel reports its real 5.10 release and embeds the configuration actually used. The [module generator](modules.py) checks dependencies with `depmod` and orders ION compatibility and TEEGRIS before the fingerprint driver. The current configuration builds 292 modules. Boot loads 291, with the input booster loaded from vendor_dlkm. Recovery omits Wi-Fi.
* **Android headers.** Bionic provides `sched_param` and the architecture-specific signal context. The private header cleanup avoids sharing the arm64 signal layout with 32-bit vendor libraries. A [Clang check](headers.sh) compiles the scheduler and signal headers for both Android targets before starting Soong.
* **Wi-Fi and SSP.** Both Broadcom drivers (`bcm4389` and `bcmdhd4375`) now advertise `NL80211_EXT_FEATURE_SAE_OFFLOAD` when firmware handles SAE so WPA3 client connections pass the kernel's `nl80211` attribute gate, and `exynos-ssp` releases the executable `struct file` reference via `fput()` on both success and error paths. Both fixes are ported from our 5.4 kernel and exercised by [sae-offload.py](../../tests/sae-offload.py) and [ssp-path.py](../../tests/ssp-path.py).
* **Scope.** The [kernel patch](kernel.patch) applies to [FlopKernel-Series revision 820a163](https://github.com/FlopKernel-Series/flop_exynos2100_kernel-5.10/tree/820a163c6d9ac8223102dd181a28e3dd77160890). [build.sh](build.sh) checks the resulting Git tree. [device.patch](device.patch) applies inside the isolated Android build. Neither the normal build scripts nor the published update channels select this port.

## Reproduce the build

Use a prepared `cnb` checkout with the project patches, matching vendor files and existing userdebug outputs for the selected models. The build expects the source tree's `out` symlink to point to the Global output outside the source tree. Set `P3SKS_OUT` for a separate Korean output. Use a Linux host with the Android build prerequisites, Git, Python 3, a C compiler, ccache, and bubblewrap with unprivileged overlay support. Put `FLOPPY_OUT` on a local filesystem with space for the generated Android graph and all changed files.

Run these commands from the repository root. Build one model at a time. Only the initial kernel fetch needs network access on a prepared host.

```bash
export EVO_ROOT="$HOME/builds/evox-cnb"
export P3SKS_OUT="$HOME/evox-out-p3sks"
export FLOPPY_OUT="$PWD/out/floppy-510"
export JOBS=10 AKCODE_PROGRESS_DEBUG=1
mkdir -p "$FLOPPY_OUT"
bash tools/floppy-510/build.sh kernel >"$(mktemp "$FLOPPY_OUT/kernel.XXXXXX")" 2>&1
bash tools/floppy-510/build.sh p3sks >"$(mktemp "$FLOPPY_OUT/p3sks.XXXXXX")" 2>&1
bash tools/floppy-510/build.sh p3s >"$(mktemp "$FLOPPY_OUT/p3s.XXXXXX")" 2>&1
```

Stop on a nonzero exit. For a local source checkout, set `FLOPPY_SRC` to the exact patched tree for every command. The default downloads the pinned source into `$FLOPPY_OUT/kernel`. Use a fresh `FLOPPY_OUT` when changing the pin, patches or Android seed. The private overlays keep generated files separate from release outputs. The packager uses Android public test keys and leaves KernelSU out.

The [module staging step](module-dirs.sh) hides the seed's 5.4 modules inside the private overlay. The new modules stay on the same filesystem as Android's staging directories so the image builder can hard-link them.

After a successful build, [verify.py](verify.py) checks the full OTA signature, model assertions before writes, boot and recovery kernel, image hashes, device trees, module versions and symbol CRCs. It extracts the vendor image and checks the model, display composer, USB and fingerprint services, TEEGRIS interfaces and QBT device permissions. It copies the full ZIP and its SHA-256 to `$FLOPPY_OUT/<variant>/artifacts/`. Run `sha256sum -c *.zip.sha256` there. Verification does not flash a phone or upload files.

## Flashable kernel packages and the test channel

[flashable.py](flashable.py) takes a verified 5.10 full ZIP and the published December 29 ZIP for one model and writes two recovery ZIPs. The kernel package writes BOOT, vendor_boot, DTBO and vendor_dlkm, and only over the unmodified December 29 ROM. The restore package writes the release copies of the same four. Neither writes vendor, recovery or user data. The 5.10 vendor image can rewrite recovery through `install-recovery.sh`, so the kernel package also leaves out its late QBT permission rule. Each package is signed, then run through Android's updater simulator for both accepted and rejected cases.

[publish.py](publish.py) `stage` records the file hashes in [ota/experimental.json](../../ota/experimental.json) and `upload` sends those bytes to R2 without replacing anything. It never writes `builds/`. The Worker serves `experimental/<variant>.json` from that record. Deploy the Worker after the upload is verified. The download page shows the section only beside the exact December 29 ROM.

Installed phones keep using the stable feed. A tester can opt in until the next reboot with rooted debugging:

```bash
adb root
adb shell setprop evolution.updater.uri https://evolutionx.appaiproxy.com/experimental/{device}.json
```

The experimental full ZIPs are stored under the stable file name pattern, since the installed Updater rejects any other. Browsers download them with an `Experimental-` name.

## Phone test

Back up off the device and keep the complete matching release, recovery and stock firmware available. Follow the [installation guide](../../docs/INSTALL.md) for model and firmware precautions. Stop on any installation assertion or verification failure. Keep the bootloader unlocked. Returning to an older build may require a clean install and data loss.

Use only the matching full experimental ZIP. Do not mix 5.4 modules, another model's images, an AnyKernel installer or a root package into the test. A BOOT-only restore leaves other partitions changed.

1. Establish a baseline on the published ROM with the same adapter and sensor. Record model, firmware and build date. Test enrollment and USB OTG at WQHD+ first.
2. On 5.10, confirm normal boot, enforcing SELinux and the kernel version `5.10.276-Floppy-v2.0.0-p3s`. Test a fresh enrollment, repeated lock screen and AOD unlocks, suspend, and another unlock after a reboot and PIN entry.
3. After boot and unlock, attach a known-good OTG mouse, then a spare FAT32 or exFAT drive. Check enumeration, transfer a test file, safely eject, unplug and reconnect. Confirm that Android's USB data restriction still works. Check normal USB device mode when reconnected to a PC.
4. Switch WQHD+ → FHD+ → WQHD+ at 60 and 120 Hz. Check all four touch corners, the fingerprint target, lock screen and AOD. Repeat the USB and fingerprint checks after another cold boot.
5. Check calls, mobile data, Wi-Fi, camera, charging and thermal behavior on each model before considering wider use.

For a failure, run `python3 -B scripts/check_device.py` with one authorized ADB device. Wireless debugging leaves the USB port free for the adapter. Compare the `hardware` section before and after connecting it.

* `experimental_510` identifies the kernel release string. Check `visible_qbt_nodes`, `qbt_permissions_match`, `visible_tee_nodes` and `fingerprint_service` first.
* Compare `usb_data_role`, `otg_online`, `usb_device_count` and `mounted_public_volumes` to distinguish host negotiation, power, enumeration and mounting.
* `driver_events` counts selected QBT and USB messages from the recent kernel log when available. A null result means there were no visible matches. An older boot message may already have left the buffer.

Include the failing step and ZIP checksum. Review the output and remove personal details before sharing it. Never share fingerprint templates or raw biometric data.

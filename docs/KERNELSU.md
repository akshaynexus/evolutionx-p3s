# Optional KernelSU Next

## Private-key builds

**Experimental. Not tested on a phone.** Choose the package matching your kernel (or switch between **Linux 5.4 · Default** and **Linux 5.10 · Experimental** in the Root tab on each model's download page). Both bundle the verified official [KernelSU Next v3.5.0-spoofed Manager](https://github.com/KernelSU-Next/KernelSU-Next/releases/tag/v3.5.0) (`KernelSU_Next_v3.5.0-spoofed_33808-release.apk`, SHA-256 `1685207fba72e510e3a319ad855a41d9ea2322552db3ee095709c9811b7e15ca`, v2 cert SHA-256 `79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7`) and one-step installer scripts that flash the kernel ZIP and install the Manager strictly as a normal **user app** (`/data/app`). All ZIPs work from Evolution X Recovery or UltraFox/TWRP.

### Linux 5.4 (Default · KernelSU Next v3.5.0-legacy, UAPI 7, BOOT only)

For the unmodified January 4, 2027 ROMs (restore 5.4 first if you installed the 5.10 alpha).

| Device | Recovery ZIPs | One-step install & Manager APK (user app) | Direct BOOT files | Optional module & checksums |
| --- | --- | --- | --- | --- |
| SM-G998B | [Install](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/SM-G998B-20270104-KernelSU-Next.zip) · [Restore](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/SM-G998B-20270104-restore-boot.zip) | [install-kernelsu.sh](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/install-kernelsu.sh) · [install-kernelsu.ps1](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/install-kernelsu.ps1) · [v3.5.0-spoofed APK](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/KernelSU_Next_v3.5.0-spoofed_33808-release.apk) | [Install TAR](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/SM-G998B-20270104-KernelSU-Next-boot.tar) · [Restore TAR](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/SM-G998B-20270104-restore-boot.tar) · [boot.img](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/SM-G998B-20270104-KernelSU-Next-boot.img) | [debloat-module.zip](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/debloat-module.zip) · [SHA256SUMS](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-r3/SHA256SUMS) |
| SM-G998N | [Install](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/SM-G998N-20270104-KernelSU-Next.zip) · [Restore](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/SM-G998N-20270104-restore-boot.zip) | [install-kernelsu.sh](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/install-kernelsu.sh) · [install-kernelsu.ps1](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/install-kernelsu.ps1) · [v3.5.0-spoofed APK](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/KernelSU_Next_v3.5.0-spoofed_33808-release.apk) | [Install TAR](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/SM-G998N-20270104-KernelSU-Next-boot.tar) · [Restore TAR](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/SM-G998N-20270104-restore-boot.tar) · [boot.img](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/SM-G998N-20270104-KernelSU-Next-boot.img) | [debloat-module.zip](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/debloat-module.zip) · [SHA256SUMS](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-r3/SHA256SUMS) |

### Linux 5.10 (Experimental · FloppyKernel 5.10 + KernelSU Next v3.5.0 non-legacy, UAPI 7)

Replaces `dtbo`, `vendor_boot`, `boot`, and `vendor_dlkm` with FloppyKernel 5.10.276 built with official non-legacy KernelSU Next v3.5.0 (build 33808, kprobes/syscall hooks) and all 292 matching signed modules. Accepts either the unmodified January 4 5.4 ROM or the 5.10 alpha; use the restore ZIP to return to Linux 5.4 before any OTA update.

| Device | Recovery ZIPs | One-step install & Manager APK (user app) | Optional module & checksums |
| --- | --- | --- | --- |
| SM-G998B | [Install 5.10 + KSU](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-510-r1/SM-G998B-20270104-Floppy510-KernelSU-Next.zip) · [Restore 5.4](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-510-r1/SM-G998B-20270104-Floppy510-restore-54.zip) | [install-kernelsu-510.sh](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-510-r1/install-kernelsu-510.sh) · [install-kernelsu-510.ps1](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-510-r1/install-kernelsu-510.ps1) · [v3.5.0-spoofed APK](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-510-r1/KernelSU_Next_v3.5.0-spoofed_33808-release.apk) | [debloat-module.zip](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-510-r1/debloat-module.zip) · [SHA256SUMS](https://evolutionx.appaiproxy.com/signed/p3s/v12.5-20270104-p3s/kernelsu-next-510-r1/SHA256SUMS) |
| SM-G998N | [Install 5.10 + KSU](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-510-r1/SM-G998N-20270104-Floppy510-KernelSU-Next.zip) · [Restore 5.4](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-510-r1/SM-G998N-20270104-Floppy510-restore-54.zip) | [install-kernelsu-510.sh](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-510-r1/install-kernelsu-510.sh) · [install-kernelsu-510.ps1](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-510-r1/install-kernelsu-510.ps1) · [v3.5.0-spoofed APK](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-510-r1/KernelSU_Next_v3.5.0-spoofed_33808-release.apk) | [debloat-module.zip](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-510-r1/debloat-module.zip) · [SHA256SUMS](https://evolutionx.appaiproxy.com/signed/p3sks/v12.5-20270104-p3sks/kernelsu-next-510-r1/SHA256SUMS) |

Run `bash install-kernelsu.sh` / `.\install-kernelsu.ps1` (for Linux 5.4) or `bash install-kernelsu-510.sh` / `.\install-kernelsu-510.ps1` (for Linux 5.10) to download and verify the files, sideload the ZIP in recovery, wait for Android boot, and install the official spoofed Manager strictly as a normal **user app** (`/data/app`). Sideload the matching restore ZIP before a system update. The steps and warnings in the sections below apply, with the January 4 filenames.

### Modules and removing system apps

KernelSU Next mounts module files only through a metamodule. Without one, a module that changes system files installs and then does nothing. Install [meta-overlayfs v1.3.1](https://github.com/KernelSU-Modules-Repo/meta-overlayfs/releases/tag/v1.3.1) in the Manager and reboot before other modules. Magisk needs no metamodule.

The system partitions are read-only, so system apps cannot be deleted. The [app-removal module](../tools/debloat/README.md), `debloat-module.zip` in the same folder as the root files, hides the ones you list and brings them back when disabled. `adb shell pm uninstall -k --user 0 <package>` removes an app for your user without root.

## December 29 builds

**Experimental. These optional root packages still need phone testing.** The main ROM and OTA channel stay unrooted. These optional files replace only BOOT. Android and its installed modules stay in place. The [Korean Beta boot report](HARDWARE_STATUS.md#december-29-releases) covers the regular ROM. The checksummed README files in the optional BOOT archives describe launch-day testing.

Keep an off-device backup, your matching unmodified [ROM and recovery files](INSTALL.md), and a complete stock firmware package. Unlocking erases data. Custom software can permanently trip Knox, break payment apps or prevent boot. Do not relock with a custom boot chain. This guide makes no Play Integrity guarantees.

## Install a BOOT update

Start with the working, unmodified December 29, 2026 ROM for your model. Test normal boot, calls, Wi-Fi and encryption first. Confirm the model in Download Mode and check the [bootloader and modem](INSTALL.md). Both variants can report `p3s` in Android. Remove Magisk or any other custom kernel before starting. Never combine root methods.

- SM-G998B or SM-G998B/DS requires bootloader `G998BXXSJHZC2` and modem `G998BXXSJHZA6`.
- SM-G998N requires Korean KOO bootloader `G998NKSSCHZA9` and modem `G998NKOSCHZA5`. Never downgrade the bootloader.

| Device | Evolution X Recovery | Verification and mirror |
| --- | --- | --- |
| SM-G998B / DS | [Install ZIP](https://evolutionx.appaiproxy.com/p3s/v12.5-20261229-p3s/kernelsu-next/SM-G998B-20261229-KernelSU-Next.zip) · [Restore ZIP](https://evolutionx.appaiproxy.com/p3s/v12.5-20261229-p3s/kernelsu-next/SM-G998B-20261229-restore-boot.zip) | [SHA256SUMS](https://evolutionx.appaiproxy.com/p3s/v12.5-20261229-p3s/kernelsu-next/SHA256SUMS) · [SourceForge](https://sourceforge.net/projects/evolutionx-p3s/files/p3s/v12.5-20261229-p3s/kernelsu-next/) |
| SM-G998N (Beta) | [Install ZIP](https://evolutionx.appaiproxy.com/p3sks/v12.5-20261229-p3sks/kernelsu-next/SM-G998N-20261229-KernelSU-Next.zip) · [Restore ZIP](https://evolutionx.appaiproxy.com/p3sks/v12.5-20261229-p3sks/kernelsu-next/SM-G998N-20261229-restore-boot.zip) | [SHA256SUMS](https://evolutionx.appaiproxy.com/p3sks/v12.5-20261229-p3sks/kernelsu-next/SHA256SUMS) · [SourceForge](https://sourceforge.net/projects/evolutionx-p3s/files/p3sks/v12.5-20261229-p3sks/kernelsu-next/) |

1. Save **both ZIPs** and the matching KernelSU checksum list in their own folder. These files use public Android test keys. Check against the [published SHA-256 values](../ota/kernelsu.json). In PowerShell use `Get-FileHash *.zip -Algorithm SHA256 | Format-List`. On Linux use `sha256sum -c --ignore-missing SHA256SUMS` and confirm both ZIPs report OK.
2. In the corresponding Evolution X Recovery choose **Apply update → Apply from ADB**. Connect only this phone. In the folder above run the install command for your model.
3. Wait for recovery to report success and reboot to system. **Stop on a mismatch or signature warning.** Never use a direct write to override a rejection.
4. Check that `adb shell getenforce` reports `Enforcing`. Install the official [KernelSU Next v3.4.2 Manager](https://github.com/KernelSU-Next/KernelSU-Next/releases/tag/v3.4.2). Verify the built-in driver and test grant and denial with a trusted app. Repeat after a cold boot. If Manager reports Unsupported or services fail, restore BOOT. Test radio, Wi-Fi, fingerprint, cameras and charging before adding modules.

| Model | Install once | Restore only this test kernel |
| --- | --- | --- |
| SM-G998B / DS | `adb sideload SM-G998B-20261229-KernelSU-Next.zip` | `adb sideload SM-G998B-20261229-restore-boot.zip` |
| SM-G998N (Beta) | `adb sideload SM-G998N-20261229-KernelSU-Next.zip` | `adb sideload SM-G998N-20261229-restore-boot.zip` |

The signed recovery ZIP checks the exact model, bootloader and installed BOOT, vendor_boot and dtbo before the first write. It verifies BOOT after writing. A missing model property stops installation. The comparison uses the partition images written by the full ROM ZIP. Standalone images may have different footers. Check the modem separately.

## Return to the regular kernel

Use the **restore ZIP** from the same row through recovery. This package checks the installed candidate and restores the byte-identical original BOOT. If other partitions changed, use the [matching full unmodified ROM](INSTALL.md#updating-later) to restore a consistent set. Confirm normal boot before an update. Each full OTA replaces BOOT. Never reuse a modified image across builds.

## Direct BOOT writes for developers

**Odin and Heimdall skip the ZIP’s checks.** Only consider them after independent verification of the same prerequisites. Check the matching KernelSU SHA-256 list above. Choose one route. Leave recovery, vendor_boot, dtbo, vbmeta and the PIT untouched.

| Model | Windows · Odin AP | Linux · Heimdall BOOT |
| --- | --- | --- |
| SM-G998B / DS | [Install TAR](https://evolutionx.appaiproxy.com/p3s/v12.5-20261229-p3s/kernelsu-next/SM-G998B-20261229-KernelSU-Next-boot.tar) · [Restore TAR](https://evolutionx.appaiproxy.com/p3s/v12.5-20261229-p3s/kernelsu-next/SM-G998B-20261229-restore-boot.tar) | [KernelSU boot image](https://evolutionx.appaiproxy.com/p3s/v12.5-20261229-p3s/kernelsu-next/SM-G998B-20261229-KernelSU-Next-boot.img) |
| SM-G998N (Beta) | [Install TAR](https://evolutionx.appaiproxy.com/p3sks/v12.5-20261229-p3sks/kernelsu-next/SM-G998N-20261229-KernelSU-Next-boot.tar) · [Restore TAR](https://evolutionx.appaiproxy.com/p3sks/v12.5-20261229-p3sks/kernelsu-next/SM-G998N-20261229-restore-boot.tar) | [KernelSU boot image](https://evolutionx.appaiproxy.com/p3sks/v12.5-20261229-p3sks/kernelsu-next/SM-G998N-20261229-KernelSU-Next-boot.img) |

- **Odin** · Select only the matching TAR in AP. Confirm it contains just `boot.img`. Leave Auto Reboot and Re-Partition off. Wait for PASS. The restore TAR returns BOOT to the original Evolution X image.
- **Heimdall** · In [Download Mode](INSTALL.md#optional-root) check `heimdall detect` and `heimdall print-pit --no-reboot`. Verify BOOT maps to boot.img. In that same session use `heimdall flash --resume --BOOT FILE --no-reboot` with `FILE` replaced by the exact model-specific KernelSU image above. Omit `--resume` in a fresh session. Restore with the verified original `boot.img` from the installed ROM. Never flash a raw kernel `Image`.
- After success hold Volume Down and Power until the display goes black. Release both to boot.

## Which kernel

Both builds use the same Exynos 2100 Linux 5.4.305 configuration. [KernelSU Next](https://github.com/KernelSU-Next/KernelSU-Next#compatibility) requires a built-in driver on this generation. Use the [pinned kernel](https://github.com/EvolutionXS21UE/kernel_samsung_universal2100/tree/3203d47eb2ff140d9e1ed2859c48bd86efcbba4e) with its existing integration. The optional [configuration fragment](../tools/kernelsu-next/ksu-next.config) selects KernelSU Next and the existing manual hooks. It keeps SELinux, manager verification and per-app policies enabled in the build. It adds no concealment options.

The original ARM64 kernel and module headers identify `5.4.305-Floppy-V--g3203d47eb2ff` on both models. The kernel’s [compatibility setting](https://github.com/EvolutionXS21UE/kernel_samsung_universal2100/blob/3203d47eb2ff140d9e1ed2859c48bd86efcbba4e/kernel/sys.c#L1599-L1615) can report 5.10 to selected callers. Do not choose a replacement kernel from a version shown in an app. See the [FloppyKernel 2.0 compatibility checks](HARDWARE_STATUS.md#floppykernel-20-and-linux-510). A BOOT-only restore cannot undo a third-party installer’s changes to vendor_boot and DTBO.

[Chiclet v7.1](https://github.com/xfwdrev/android_kernel_samsung_ex2100/releases/tag/v7.1) also uses Linux 5.4.305. [FlopKernel's downloads](https://github.com/FlopKernel-Series/flop_exynos2100_kernel/releases) list older Android targets. Matching the SoC or Linux version alone does not establish Android 17 compatibility, module compatibility or a performance benefit. Avoid generic GKI boot images and packages intended for stock One UI.

## Build just the kernel

Work on Linux from the root of this repository. Point `EVO_ROOT` at a synced `cnb` checkout and use Python 3.11+, Java, Bubblewrap, `bc`, `bison`, `flex`, Git, GNU Make and the normal Android host toolchain. Use an executable temporary volume with room for the kernel build. Each invocation uses a fresh snapshot of the pinned kernel so Kbuild cannot edit the checkout. Keep the private files out of release directories.

```bash
export EVO_ROOT="$HOME/builds/evox-cnb"
export HOST_BIN="$HOME/evox-out/host/linux-x86/bin"
bash tools/kernelsu-next/check.sh kernel out/ksu-kernel
```

The isolated build compiles the ARM64 kernel and modules, checks the exported symbol versions and saves the verified kernel in a new folder. Share that kernel between these two releases. Build the following packages separately because their original BOOT images and firmware requirements differ. For a quick build check without saving a kernel, use `check.sh driver` or `check.sh full`.

## Package for one model

Use that model’s existing, verified, unmodified ZIP in `$HOME/Downloads`. Set `HOST_BIN` to the directory with `avbtool`, `fsck.erofs`, `signapk`, `check_ota_package_signature` and `update_host_simulator` from the Android build. The helper requires the original test certificate and key in the synced tree. Local builds use different filenames. Keep them separate from the public packages and verify them with their own local checksum list.

**International SM-G998B and SM-G998B/DS only** · [Checksums](../ota/checksums/v12.5-20261229-p3s.sha256)

```bash
python3 -B tools/kernelsu-next/package.py p3s \
  "$HOME/Downloads/EvolutionX-17.0-20261229-p3s-12.5-Unofficial.zip" \
  out/ksu-kernel out/ksu-p3s --android "$EVO_ROOT" --tools "$HOST_BIN"
```

**Korean SM-G998N only** · [Checksums](../ota/checksums/v12.5-20261229-p3sks.sha256) · **Beta ROM · KernelSU Next untested on hardware**

```bash
python3 -B tools/kernelsu-next/package.py p3sks \
  "$HOME/Downloads/EvolutionX-17.0-20261229-p3sks-12.5-Unofficial.zip" \
  out/ksu-kernel out/ksu-p3sks --android "$EVO_ROOT" --tools "$HOST_BIN"
```

The helper checks the exact ROM hash, embedded configuration, kernel release, boot header and indexed modules. It must reproduce the original BOOT byte for byte before replacing the kernel. The compressed ramdisk, command line, model fingerprint and footer format are preserved. No change to vbmeta, vendor_boot, dtbo, recovery, firmware or system is included. The recovery ZIP uses the ROM’s updater binary. Its model, bootloader and partition guards run before the only BOOT write. The script checks BOOT again after writing.

Run `sha256sum -c SHA256SUMS` inside the new model folder and keep the full set on another machine. Only `boot.img`, its single-member TAR and the KernelSU ZIP contain the new kernel. The files named `original-boot.img` and `*-restore*` contain the unmodified original. Never use any of these images on a different release.

### December 29 host results

The isolated kernel build linked an ARM64 Image and 284 modules. The boot images for both models contain the same extracted kernel configuration as the baseline defconfig. Only `KSU_NEXT`, `KSU_MANUAL_HOOK` and `KSU` changed to `y`. SELinux and module version checks remain enabled. The built-in driver reported manual hooks and version `33355` (`v3.4.2-legacy`). No tracked file content in the disposable source snapshot changed.

The full release suffix and exported symbol versions match. In each ZIP, the 284 indexed vendor modules use 2,922 distinct symbols. All 17,042 version checks matched the candidate’s `Module.symvers`. The 283 indexed vendor boot modules and 281 recovery modules also matched. The [international artifacts contain additional unindexed files](HARDWARE_STATUS.md#december-29-releases). These comparisons cannot prove runtime compatibility, CFI safety or successful module loading. If a future kernel changes module requirements, update the affected partitions together and revalidate them.

The four public ZIPs passed signature checks against both models’ recovery trust stores. In the isolated Android updater simulation, install and rollback wrote only BOOT. Missing or wrong models, bootloaders, modified BOOT, vendor_boot and dtbo were rejected without writes. The simulator uses temporary files for BOOT, vendor_boot and dtbo. It cannot establish that a specific phone will accept a signature, expose the expected properties or boot. Stop on any mismatch.

**Manager check.** The [standard v3.4.2 release APK](https://github.com/KernelSU-Next/KernelSU-Next/releases/tag/v3.4.2) has package `com.rifsxd.ksunext` and version code `33355`. The v2 signing certificate is 998 bytes. Its SHA-256 matches the [pinned Kbuild](https://github.com/EvolutionXS21UE/kernel_samsung_universal2100/blob/3203d47eb2ff140d9e1ed2859c48bd86efcbba4e/drivers/kernelsu/kernel/Kbuild). Leave manager verification enabled. Check the **APK** digest separately.

```text
APK SHA-256          774a5511f7034a4930e881114e202319cbdc34c5aaaa5c7c6b6d2902364e4c58
Certificate SHA-256  79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7
```

No manager interaction or root permission was tested on hardware. Do not use modified managers or third-party prepatched images.

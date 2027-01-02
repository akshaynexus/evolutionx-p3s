# Optional S21 Ultra Fox recovery

**Experimental.** Use Evolution X Recovery for the supported install and OTA path (and for the optional 5.10 alpha / KernelSU Next recovery ZIPs, which check the shipped recovery partition). This project builds a separate recovery from the [S21 Ultra Fox R13](https://xdaforums.com/t/recovery-sm-g998b-s21-ultra-fox-recovery-r13-stable-orangefox-r12-0-base.4810384/) work. Nothing here changes the ROM ZIP, the default recovery, the OTA feed or the bootloader. Both models need hardware testing.

| Model | Odin AP TAR | Raw recovery image | Checksums & notices |
| --- | --- | --- | --- |
| SM-G998B / DS (`p3s`) | [UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40.tar](https://evolutionx.appaiproxy.com/p3s/ultrafox/UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40/UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40.tar) | [UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40.img](https://evolutionx.appaiproxy.com/p3s/ultrafox/UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40/UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40.img) | [SHA256SUMS](https://evolutionx.appaiproxy.com/p3s/ultrafox/UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40/SHA256SUMS) · [NOTICE.md](https://evolutionx.appaiproxy.com/p3s/ultrafox/UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40/NOTICE.md) · [sources.txt](https://evolutionx.appaiproxy.com/p3s/ultrafox/UltraFox-EvoX-SM-G998B-experimental-7cd960ab9d40/sources.txt) |
| SM-G998N (`p3sks`) | [UltraFox-EvoX-SM-G998N-experimental-588400ef59a7.tar](https://evolutionx.appaiproxy.com/p3sks/ultrafox/UltraFox-EvoX-SM-G998N-experimental-588400ef59a7/UltraFox-EvoX-SM-G998N-experimental-588400ef59a7.tar) | [UltraFox-EvoX-SM-G998N-experimental-588400ef59a7.img](https://evolutionx.appaiproxy.com/p3sks/ultrafox/UltraFox-EvoX-SM-G998N-experimental-588400ef59a7/UltraFox-EvoX-SM-G998N-experimental-588400ef59a7.img) | [SHA256SUMS](https://evolutionx.appaiproxy.com/p3sks/ultrafox/UltraFox-EvoX-SM-G998N-experimental-588400ef59a7/SHA256SUMS) · [NOTICE.md](https://evolutionx.appaiproxy.com/p3sks/ultrafox/UltraFox-EvoX-SM-G998N-experimental-588400ef59a7/NOTICE.md) · [sources.txt](https://evolutionx.appaiproxy.com/p3sks/ultrafox/UltraFox-EvoX-SM-G998N-experimental-588400ef59a7/sources.txt) |

| Intended phone | Build selection | Reference firmware | Embedded board overlays |
| --- | --- | --- | --- |
| SM-G998B or SM-G998B/DS | `p3s`, both profiles | `G998BXXSJHZC2` | 8 × `P3S_EUR_OPENX` |
| SM-G998N | `p3sks`, stable `cnb` only | KOO/OKR `G998NKSSCHZA9`, modem `G998NKOSCHZA5` | 9 × `P3S_KOR_SINGLEX` |

Both products report `ro.product.device=p3s`. Check the full hardware model in Download Mode. OrangeFox identifies the image as `EvoX-SM-G998B` or `EvoX-SM-G998N` in its variant field and `ro.orangefox.variant`. Never cross-flash these files. Odin cannot enforce the model printed on the archive. Other S21 variants, including Snapdragon devices, are excluded.

## Origin and limits

[malick186's R13 Stable](https://github.com/malick186/s21-ultra-fox-recovery/releases/tag/r13.0-p3s-stable) is based on OrangeFox R12.0. The author verified boot, USB ADB and PIN unlock with Test 11 on one SM-G998B running a custom Android 17 ROM. R13 repackaged that build. Those tests do not cover this port or an SM-G998N. Keep the [original install and rollback notes](https://github.com/malick186/s21-ultra-fox-recovery/blob/7ff3313dcfdd81cd3303bce78d609a151e64f9e2/INSTALL.md) with the original download.

The December 24 Evolution X vendor image ships `android.hardware.keymaster@4.0-service.samsung`. Original R13 starts a different executable. We use [Czekoloczek's Android 17 recipe](https://github.com/Czekoloczek/orangefox-p3s-ci/tree/33f190d14b1563170402dedf9bc87eb7b656b333), which incorporates malick186's patches, the Samsung service path, an in-memory VINTF view for the older recovery, newer vold support and USB changes. The recipe runs the SSP clients from RAM to let go of vendor files before installation. This remains necessary because the recovery uses xfwdrev's kernel and modules, independent of our ROM kernel.

The p3s changes describe the December OTA's six logical partitions and stop the installer on unmount errors. Each output embeds just one family of the recovery kernel's original board overlays. The Korean build also checks the DTBO table from the matching Korean AP prepared locally. It does not package the stock AP, BL, CP or CSC. See the [complete attribution and licensing notes](../recovery/ultrafox/NOTICE.md), including OrangeFox, TeamWin, xfwdrev and Flopster101.

**Encrypted storage may stay locked.** The bootloader can report different OS and patch metadata to Samsung's TEE for the version 2 recovery header and the ROM's version 3 boot header. The December 24 Evolution X images record Android 17 and December 2026. R13's header records Android 14 and a December 2099 placeholder. The placeholder does not describe installed security fixes. An otherwise working PIN may be rejected. This build keeps the upstream header convention. It never rewrites `vbmeta`, changes verification flags or migrates storage keys to obtain access. Preserve encryption and do not format data to troubleshoot a failed unlock. The recovery runs in an engineering environment with permissive SELinux and early ADB. Use a trusted computer and cable.

## Build locally

Use a regular user on x86-64 Linux, Git, Android Repo, Python 3.9+, Bash, `flock`, a C++17 compiler and the [upstream host packages](https://github.com/Czekoloczek/orangefox-p3s-ci/blob/33f190d14b1563170402dedf9bc87eb7b656b333/.github/workflows/build.yml). Reserve at least 100 GB for one checkout and build. Start in a clean shell. Use a new directory without spaces, outside any Android checkout or release staging area. `fetch` downloads a separate Android 12.1 recovery platform. It refuses to replace an existing workspace.

```bash
export EVO_BRANCH=cnb
export EVO_VARIANT=p3s
FOX_WORK="$HOME/builds/p3s-fox"
./scripts/ultrafox.sh fetch "$FOX_WORK"
./scripts/ultrafox.sh prepare "$FOX_WORK"
python3 -B tests/ultrafox-unmount.py "$FOX_WORK"
./scripts/ultrafox.sh build "$FOX_WORK"
```

The pinned recipe verifies 248 platform commits and replaces the TWRP recovery sources with the pinned OrangeFox sources. `prepare` applies the upstream and local changes once. `build` creates only the recovery target. The two profiles use the same recovery platform. Select `EVO_BRANCH=cnb-q2` for the international QPR2 environment. Set `SYNC_JOBS` and `BUILD_JOBS` to adjust the default three download jobs and four build jobs.

AK Code reads interactive terminal output directly. For a build redirected to a log, `ultrafox.sh` uses the pinned [akcode-progress Rust crate](https://github.com/akshaynexus/akcode-progress/tree/7bf783e43804970e5bba434960cae43efa125f35) to report the model, branch and main Ninja counts to the current thread. Completion includes image and archive checks. Set `AKCODE_PROGRESS_DEBUG=1` to see HTTP status changes. See the [build progress guide](../AGENTS.md) for attaching to an existing job and reporting from another machine. Outside AK Code the build needs no reporter.

For an experimental Korean build, first follow the [Korean device preparation guide](https://github.com/EvolutionXS21UE/device_samsung_p3s/blob/463884cbc7b5ca6be252b7bb0b85060ad62142ce/korea/README.md) using your own matching stock firmware. Set `EVO_ROOT` to that prepared stable Android checkout. Reuse the prepared recovery source, building one variant at a time. The outputs have separate `out-p3s` and `out-p3sks` directories.

```bash
EVO_BRANCH=cnb EVO_VARIANT=p3sks ./scripts/ultrafox.sh build "$FOX_WORK"
```

Look under `$FOX_WORK/artifacts/` for the model and image hash. Inside that directory run `sha256sum -c SHA256SUMS`. Each TAR contains a single `recovery.img` identical to its raw image. The packaging step checks the 64 MiB limit, boot header, Samsung footer, kernel, device tree, model-specific overlay table, partition entries, service path, recovery code and embedded credits. The metadata includes the pinned sources and local patch hashes. Existing packages are left intact. If packaging alone failed, use `package` with the same workspace and variant after correcting the error.

Only the model-specific outputs in `artifacts` go through these checks. Ignore upstream intermediate files in the build tree. Keep the notices and source record with each local test set. No publication or flashing step is included.

## Host checks

Run these from the Evolution X build scripts repository. The first command needs only the sources here. The other two use the prepared recovery workspace.

```bash
python3 -B -m unittest discover -s tests
python3 -B tests/ultrafox-unmount.py "$FOX_WORK"
python3 -B tests/ultrafox-boards.py "$FOX_WORK"
```

The unmount test compiles the installer guard with simulated failures on all five auxiliary mounts. The board test uses libfdt to apply each overlay to a fresh copy of the recovery base tree and checks coverage of revisions 2 through 32. If needed, pass `--libfdt /path/to/libfdt.so`. Add `--korean-dtbo "$EVO_ROOT/vendor/samsung/p3sks/dtbo.img"` to compare coverage with the prepared Korean AP. These tests cannot establish which overlay a particular bootloader selects.

## Hardware test plan

1. Use an already unlocked test phone, a complete off-device backup, the exact original firmware and a known-working recovery for that model. Confirm that Download Mode and the rollback route are available before testing. Keep the shipped Evolution X recovery available separately.
2. Check display colours, brightness, physical buttons, touch across the panel, screen sleep and wake, USB ADB and MTP reconnects. If ADB is missing, test toggling MTP once. Check that the boot properties and the embedded build label agree.
3. With recovery already booted, run `python3 scripts/check_device.py --recovery p3s` or `python3 scripts/check_device.py --recovery p3sks`. This only reads properties, the label and selected log markers. Unknown values appear as `null`. Check the reported boot model, firmware, OrangeFox variant and embedded label separately. Stop on any mismatch. Check the Korean modem version independently before testing a Korean OTA.
4. Enter an existing PIN locally, never over ADB. Confirm the primary user unlocks and a known file is readable without changing it. A mounted data partition alone does not prove credential access. If it fails, reboot to the working recovery or Android and preserve all data.
5. Check sideload transport first with a purpose-built, non-writing test ZIP. Confirm vendor and other logical mounts release, and check return to Android. Use a separate test session for a signed, model-appropriate OTA. Check the package assertions before any write. Verify the resulting recovery, Android boot, encryption, SIM and data afterward. A successful no-write test cannot validate an OTA.

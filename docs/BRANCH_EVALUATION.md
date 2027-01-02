# Android 17 branch selection for p3s

The default `cnb` profile retains the released 12.5 configuration. Select `EVO_BRANCH=cnb-q2` for the experimental 12.6 QPR2 port. The hardware report, installation guide and published checksums cover `cnb` only.

| Setting | `cnb` | `cnb-q2` |
| --- | --- | --- |
| Evolution-X manifest | [cnb](https://github.com/Evolution-X/manifest/tree/cnb), tracking the branch | [196dcc31](https://github.com/Evolution-X/manifest/tree/196dcc31c83f8d9e3cb4aa937efb2a5de03702f7), pinned |
| Default AOSP tag | `android-17.0.0_r1` | `android-17.0.0_r2` |
| Default Lineage branch | `lineage-24.0` | `lineage-24.2` with explicit 24.0 dependencies |
| Release config | `cp2a` | `cp4a` |
| Source directory under `BASE_DIR` | `evox-cnb` | `evox-cnb-q2` |
| Artifact directory | `evox-p3s-artifacts` | `evox-p3s-artifacts-q2` |
| Firmware workspace | `p3s-firmware` | `p3s-firmware-q2` |
| Disk cache | `evox-ccache` | `evox-ccache-q2` |

`BASE_DIR` defaults to `/mnt/disks/build` when present and `$HOME/builds` otherwise. Set `EVO_BRANCH` for every step, including optional blob extraction. Use separate directories when overriding `EVO_ROOT`, `ARTIFACTS_DIR`, `FW_DIR` or cache paths. The scripts check the existing manifest and vendor target before changing a tree. A previous QPR2 manifest revision needs an explicit update or a new source directory.

## Pinned QPR2 source

The 2026-12-26 evaluation used [Evolution-X/build](https://github.com/Evolution-X/build/blob/53d4855eca6a70b7b807ec7d4159d96127d252f0/core/build_id.mk) (`CP4A.261205.010`), [vendor target](https://github.com/Evolution-X/vendor_evolution/blob/15000cc3411b2b84baa7f3c44b85dfd54bf487a1/vars/aosp_target_release) and [version](https://github.com/Evolution-X/vendor_evolution/blob/15000cc3411b2b84baa7f3c44b85dfd54bf487a1/config/version.mk) (12.6). Both the platform and vendor release definitions select `cp4a`. The lunch target is `lineage_p3s-cp4a-userdebug`.

`scripts/sync.sh` initializes the upstream manifest at its commit, then installs two local manifests. Evolution X retired its `cnb-q2` branch. A shallow sync must request the commit without the missing branch, including during `repo init`. The Samsung organization still maintains its own `cnb-q2` refs.

- [cnb-q2-pins.xml](../manifests/cnb-q2-pins.xml) pins all 308 branch and review refs by name and path. The upstream manifest supplies the other fixed SHA and release tags. It also supplies the build links, project groups and remote definitions. In the default Linux checkout, `repo manifest` resolves 325 projects to SHAs including the device trees, 949 to the Android 17 r2 tag and one to the upstream Android 11 tag.
- [roomservice-cnb-q2.xml](../manifests/roomservice-cnb-q2.xml) pins 16 additional projects. All eight Samsung projects resolve from their `cnb-q2` branches. Seven external SLSI projects use `lineage-24.0`, the available Android 17 HAL branch. PhhIms uses its pinned `main` commit and recursive submodules.

On December 28, 62 of the original Evolution X project URLs were unavailable. The local manifest retains their original paths, groups and commit hashes. It uses LineageOS for 55 projects, Synkaeon for six and Evolution-X-Legacy for one. Commit fetches passed for every pin. A fresh checkout also verified representative projects from each source, including the manifest, device, Samsung HALs, telephony, pixel-style and Blueprint. This was a targeted sync.

When refreshing QPR2, update the manifest SHA and its project pins together. Resolve each moving project ref from the selected upstream manifest, preserving path overrides for projects with multiple checkouts. A full sync can produce a flattened all-SHA snapshot with `repo manifest -r -o /path/to/snapshot.xml`. Keep the [patch map](../project-patches/project-map.txt) and its patches with that snapshot because `repo manifest` records commits only.

## Compatibility checks and limits

- Both profiles use the [kernel output patch](../project-patches/kernel-out-dir.patch). Header generation starts at the Android source root, and Kbuild gets an absolute output path even when the build uses a relative directory such as `out-p3sks`. Run `scripts/apply-patches.sh` after syncing an existing tree.
- The pinned [Evolution X snippet](https://github.com/Evolution-X/manifest/blob/196dcc31c83f8d9e3cb4aa937efb2a5de03702f7/snippets/evolution.xml) includes ART, Evolver, Wi-Fi, GMS, pixel-style, SettingsGoogle and SystemUIGoogle. OTA metadata uses upstream's explicit `cnb` and `cnb-vanilla` refs. The profile remains unofficial. Upstream provides libpng and pffft through AOSP.
- [Gboard's null WindowManager guard](https://github.com/Evolution-X/frameworks_base/blob/56f67c54fe13a98d5e6622c149e43e0b9f8fff95/core/java/com/android/internal/policy/AxDialogBlurController.java) is present. The [physical SIM patch](../project-patches/frameworks_opt_telephony.patch) keeps disabled physical SIMs visible when eUICC management is unavailable. The installer skips a patch already merged upstream.
- Both profiles use the [idle modem retry guard](../project-patches/phoneswitcher-no-sim-retry.patch) and [camera overlay changes](../project-patches/pixel-camera-targets.patch). Neither profile patches `frameworks/base` keystore attestation; both inherit upstream Evolution X's PIF and TrickyStore behavior. See [hardware checks](HARDWARE_STATUS.md#hardware-attestation).
- The device retains the stock firmware base, camera IDs 50 and 52, high-frame-rate video, fingerprint calibration and Direct Boot, AOD behavior, SamsungDAP and the global session-0 SoundBoosterPlus effect. The graphics HAL update [9238b4f](https://github.com/LineageOS/android_hardware_samsung_slsi-linaro_graphics/commit/9238b4f843904b537062d4bf756d80d3b0f3763b) retains the original `modeset_only` fallback.
- QPR2 still defines the HIDL audio 7.0 implementations and the AIDL versions used for fingerprint, camera, composer and Lineage health. Its [level 7 matrix](https://github.com/Evolution-X/hardware_interfaces/blob/d8a358f49e2430bd0d95fb083c194a1b124a4da0/compatibility_matrices/Android.bp) retains the 5.4 kernel profile. The 5.4.305 kernel exceeds the 5.4.302 minimum. The static defconfig comparison accounts for `CONFIG_AS_IS_LLVM` being derived from `LLVM_IAS=1`.
- A focused source sync and offline checks passed. A full ROM build, generated VINTF check and SM-G998B testing remain pending. Verify audio and notifications, fingerprint after reboot and from AOD, all camera IDs, the keyboard, SIM visibility and IMS calling before a release.

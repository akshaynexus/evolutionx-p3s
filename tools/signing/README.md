# Private signing for the two cnb builds

The release keys live outside Git in `~/.android-certs-evox-p3s`. Keep the directory at mode 0700 and private files at 0600. These are unencrypted signing keys. Make an encrypted offline backup, verify that it can be restored, and restrict access to the signing account. Keep target files, temporary output and signing logs private. The public SHA-256 fingerprint of the OTA certificate is

```text
574B85ACA3B15CC261163F96E7BD065DA0294E8BE88B5D94B7D7D743F2A13665
```

Use the same keys for both models and future releases. If the key directory is missing, recover the backup. Never regenerate the identity of a published release. The [Android signing guide](https://source.android.com/docs/core/ota/sign_builds) explains OTA trust and APK continuity.

## December upgrade compatibility

The December 29 ROMs for both models were checked against their published SHA-256 lists. Both Updater APKs invoke [RecoverySystem.verifyPackage](https://developer.android.com/reference/android/os/RecoverySystem#verifyPackage(java.io.File,%20android.os.RecoverySystem.ProgressListener,%20java.io.File)) on downloads and imports. Both compiled Android frameworks check the signer against `/system/etc/security/otacerts.zip` and verify the signature over the package. The installed system trusts the Android test certificate alone. Its public key differs from the release key. A direct signed OTA fails before reboot, even if the user has replaced recovery. Keep `builds/` and the December experimental feeds separate from `signed/`.

The December recovery ramdisks carry the test and Lineage certificates. Both contain the same recovery executable. In [the pinned Evolution X source](https://github.com/Evolution-X/bootable_recovery/blob/c63f99d737d97004d97dcbe3b905e3d077d6c0cd/install/install.cpp#L632-L660) the normal install path skips verification. The signed builds keep that stock behaviour, so recovery installs any ZIP the user chooses. The Updater is what verifies over-the-air updates. Recovery is still rebuilt with the release certificate, which the [wipe-package check](https://github.com/Evolution-X/bootable_recovery/blob/c63f99d737d97004d97dcbe3b905e3d077d6c0cd/install/wipe_device.cpp) uses.

On an automatic OTA, [Evolution X Recovery](https://github.com/Evolution-X/bootable_recovery/blob/c63f99d737d97004d97dcbe3b905e3d077d6c0cd/recovery.cpp#L996-L1039) checks battery level, boot reason and access to the package. Both mapped and direct paths enter the installer. The [installer checks for a security patch downgrade](https://github.com/Evolution-X/bootable_recovery/blob/c63f99d737d97004d97dcbe3b905e3d077d6c0cd/install/install.cpp#L413-L449). The non-A/B ZIP's own updater script checks the device and model before writing partitions.

In the OrangeFox revision pinned by the Ultra Fox recipe, [startup processing](https://gitlab.com/OrangeFox/bootable/Recovery/-/blob/f90ffc27bbff67e4e9642bad16c74d9fba26aa0f/startupArgs.cpp#L57-67) turns an OTA request into an [OpenRecoveryScript install](https://gitlab.com/OrangeFox/bootable/Recovery/-/blob/f90ffc27bbff67e4e9642bad16c74d9fba26aa0f/openrecoveryscript.cpp#L536-581). This uses the [regular ZIP installer](https://gitlab.com/OrangeFox/bootable/Recovery/-/blob/f90ffc27bbff67e4e9642bad16c74d9fba26aa0f/twrpinstall/twinstall.cpp#L285-355), which checks its own certificate store when ZIP verification is enabled. The [non-OEM default](https://gitlab.com/OrangeFox/bootable/Recovery/-/blob/f90ffc27bbff67e4e9642bad16c74d9fba26aa0f/data.cpp#L1248) is off. OEM builds and saved settings can differ. Use the matching signed Evolution X Recovery for these releases.

Key changes alone do not trigger a data wipe. A successful ZIP verification cannot establish whether existing app data, shared user IDs, updated modules and encrypted storage survive this migration. Before offering any in-place migration, test it on the actual December builds on both models. Preserve data backups and retain the original checks on every path.

Private signing lets the Updater authenticate our releases. It does not guarantee a [Play Integrity device verdict](https://developer.android.com/google/play/integrity/verdicts). On Android 13 and later, Google also requires hardware evidence of a locked bootloader and a certified manufacturer image for `MEETS_DEVICE_INTEGRITY`. Never relock the bootloader with these images installed.

## Build and sign

Use the patched Android 17 cnb tree, matching vendor files and separate SSD outputs described in [Releasing](../../docs/RELEASING.md). The local launcher uses systemd user services, bubblewrap and the default `~/evox-out` and `~/evox-out-p3sks` paths. It binds the signed Updater changes into the build only. The app uses `/signed/{device}.json`, accepts downloads only under `/signed/<variant>/`, and checks package signatures in the normal way. Legacy builds keep their original Updater.

Run one model at a time. Use `p3sks` for SM-G998N or `p3s` for SM-G998B. The launcher defaults to two Ninja jobs, up to eight CPUs for analysis, a 30 GiB memory cap and a 2 GiB swap cap. Check available RAM and SSD space first. The January Global build needed `SIGNING_MEMORY_MAX=31G` and `SIGNING_SWAP_MAX=3G` during graph generation. The launcher prints a unit name and fresh log path. Check the log, then wait for the adjacent `.exit` file to contain 0. A missing exit file after the service stops indicates an interrupted build.

```sh
bash tools/signing/build.sh p3sks
```

For initial setup only, or after reviewing new modules added upstream, `python3 -B tools/signing/keys.py generate <product-output-or-target-files.zip>` creates missing keys. It refuses incomplete pairs. Confirm the release certificate still matches the fingerprint above before continuing.

With the matching verified 5.10 input ZIP under `out/floppy-510/<variant>/artifacts/`, run the local packaging step on the SSD. Keep the output for one build date per working directory. An interrupted signing operation may leave a partial target archive. Inspect it before retrying and use a new directory if necessary.

```sh
export SIGNED_WORK="$HOME/evox-signed"
log="$(mktemp "$SIGNED_WORK/p3sks-package.XXXXXX")"
bash tools/signing/package.sh p3sks >"$log" 2>&1
```

This signs APKs, APEX containers and payloads, recovery, vbmeta and the full OTA. The CTS shim is explicitly re-signed. Vendor and Google packages marked presigned retain their own certificates. Verification compares the OTA block data with all six dynamic partition images, reads the installed trust store and Updater with `fsck.erofs` and `debugfs`, and checks the recovery ramdisk, package signers, model guard, kernel modules and image descriptors. The alpha and restore ZIPs are signed separately and exercised with the Android host simulator. They check the recovery partition before writing. The existing unlocked-device AVB flags and userdebug configuration remain unchanged.

## Publish the signed channel

After both local jobs pass, retain the two complete `<variant>/staged` directories. Review the generated file list, model, date, checksums and release notes. The record file itself stays local. The catalog step does not contact the server.

```sh
python3 -B tools/signing/publish.py catalog "$SIGNED_WORK"
node tests/ota-signed.test.mjs
```

For an authorized release, use the R2 environment from [CDN access](../../docs/CDN.md). This step creates only immutable files under `signed/` and verifies their sizes and SHA-256 metadata. A retry reuses identical objects. No `builds/` records are modified.

```sh
log="$(mktemp "$SIGNED_WORK/upload.XXXXXX")"
AKCODE_PROGRESS_DEBUG=1 EVO_CDN_KEYRING=1 scripts/ak-progress.sh 'Evolution X · SM-G998B + SM-G998N · cnb · Signed CDN' -- python3 -Bu tools/signing/publish.py upload "$SIGNED_WORK" >"$log" 2>&1
```

After remote verification, check and deploy the Worker as in [CDN](../../docs/CDN.md#check-and-deploy-the-site). Run `python3 -B tools/signing/publish.py check "$SIGNED_WORK"` to verify the default download buttons, signed aliases and December archive for both models. The check also compares the signed feeds with the catalog, sends HEAD requests to every file and checks ranged ROM responses. Compare the previous stable and experimental endpoints with their saved responses. On a test phone, check a clean installation using the matching new recovery, update discovery, fingerprint, OTG and switching between WQHD+ and FHD+.
